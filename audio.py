"""One streaming audio player, built on Windows' own MCI (winmm.dll).

No dependencies and nothing bundled: MCI's "mpegvideo" device streams an
HTTPS MP3 through DirectShow, and supports pause, seek, volume and speed.

All MCI calls happen on one engine thread, which owns at most two devices:
the playing verse and the next verse, opened ahead so verses follow each
other without a long gap. Both are closed when playback stops, ends or the
plugin shuts down. The engine reports back through `post(dict)` with
messages of type "audio"; it never touches plugin state itself.
"""

import ctypes
import queue
import sys
import threading
import time

POLL = 0.2               # seconds between status checks while playing
STALL_AFTER = 20.0       # no progress for this long while "playing" -> error
ALIASES = ("fq_a", "fq_b")


class _Mci:
    def __init__(self):
        self.ok = sys.platform == "win32"
        if self.ok:
            self._w = ctypes.windll.winmm
            self._buf = ctypes.create_unicode_buffer(512)

    def send(self, command):
        """(error code, reply text)."""
        if not self.ok:
            return 1, ""
        code = self._w.mciSendStringW(command, self._buf, 512, None)
        return code, self._buf.value

    def error_text(self, code):
        if not self.ok:
            return "Audio needs Windows."
        buf = ctypes.create_unicode_buffer(256)
        self._w.mciGetErrorStringW(code, buf, 256)
        return buf.value or f"MCI error {code}"


class Engine:
    def __init__(self, post, mci=None):
        self._post = post
        self._mci = mci or _Mci()
        self._q = queue.Queue()
        self._thread = None
        self.volume = 0.8
        self.speed = 1.0
        # engine-thread state
        self._cur = None          # {"alias", "token", "len", "last_pos", "last_move", "paused"}
        self._pre = None          # {"alias", "urls"} opened ahead
        self._open_aliases = set()

    # Public API (any thread) -----------------------------------------------------

    def start(self):
        if not self._thread:
            self._thread = threading.Thread(target=self._run, name="quran-audio", daemon=True)
            self._thread.start()

    def play(self, token, urls, next_urls=None, start_ms=0):
        self.start()
        self._q.put(("play", token, list(urls), list(next_urls or []), int(start_ms)))

    def pause(self):
        self._q.put(("pause",))

    def resume(self):
        self._q.put(("resume",))

    def stop(self):
        self._q.put(("stop",))

    def set_volume(self, v):
        self.volume = max(0.0, min(1.0, float(v)))
        self._q.put(("volume",))

    def set_speed(self, s):
        self.speed = max(0.5, min(2.0, float(s)))
        self._q.put(("speed",))

    def shutdown(self, wait=1.5):
        if self._thread:
            self._q.put(("quit",))
            self._thread.join(wait)
            self._thread = None

    # Engine thread -----------------------------------------------------------------

    def _emit(self, ev, **fields):
        msg = {"type": "audio", "ev": ev}
        msg.update(fields)
        self._post(msg)

    def _close(self, alias):
        if alias in self._open_aliases:
            self._mci.send(f"close {alias}")
            self._open_aliases.discard(alias)

    def _close_all(self):
        for a in list(self._open_aliases):
            self._close(a)
        self._cur = None
        self._pre = None

    def _open(self, alias, urls):
        """Opens the first URL that works. Returns (ok, length_ms, error)."""
        err = "No audio address."
        for url in urls:
            self._close(alias)
            safe = url.replace('"', "")
            code, _ = self._mci.send(f'open "{safe}" type mpegvideo alias {alias}')
            if code:
                err = self._mci.error_text(code)
                continue
            self._open_aliases.add(alias)
            self._mci.send(f"set {alias} time format milliseconds")
            code, length = self._mci.send(f"status {alias} length")
            try:
                n = int(length)
            except ValueError:
                n = 0
            if code or n <= 0:
                err = "The audio file could not be read."
                self._close(alias)
                continue
            return True, n, ""
        return False, 0, err

    def _apply(self, alias):
        self._mci.send(f"setaudio {alias} volume to {int(self.volume * 1000)}")
        self._mci.send(f"set {alias} speed {int(self.speed * 1000)}")

    def _status(self, alias):
        code, mode = self._mci.send(f"status {alias} mode")
        code2, pos = self._mci.send(f"status {alias} position")
        try:
            p = int(pos)
        except ValueError:
            p = 0
        return (mode if not code else "error"), p

    def _do_play(self, token, urls, next_urls, start_ms):
        if self._cur:
            self._close(self._cur["alias"])
            self._cur = None
        pre = self._pre
        self._pre = None
        if pre and pre["urls"] == urls:
            alias = pre["alias"]
            code, length = self._mci.send(f"status {alias} length")
            n = int(length) if not code and length.isdigit() else 0
            if n <= 0:
                self._close(alias)
                alias = None
        else:
            if pre:
                self._close(pre["alias"])
            alias = None
        if alias is None:
            self._emit("loading", token=token)
            alias = ALIASES[0]
            ok, n, err = self._open(alias, urls)
            if not ok:
                self._emit("error", token=token, msg=err)
                return
        if not self._q.empty() and self._peek_supersedes():
            self._close(alias)       # a newer play/stop arrived while we were opening
            return
        self._apply(alias)
        start = max(0, min(start_ms, n - 200)) if start_ms else 0
        code, _ = self._mci.send(f"play {alias} from {start}" if start else f"play {alias}")
        if code:
            self._close(alias)
            self._emit("error", token=token, msg=self._mci.error_text(code))
            return
        now = time.monotonic()
        self._cur = {"alias": alias, "token": token, "len": n, "last_pos": start,
                     "last_move": now, "paused": False}
        self._emit("playing", token=token, pos=start, len=n)
        if next_urls:
            other = ALIASES[1] if alias == ALIASES[0] else ALIASES[0]
            ok, _, _ = self._open(other, next_urls)
            if ok:
                self._pre = {"alias": other, "urls": next_urls}

    def _peek_supersedes(self):
        with self._q.mutex:
            return any(c[0] in ("play", "stop", "quit") for c in self._q.queue)

    def _poll(self):
        cur = self._cur
        if not cur or cur["paused"]:
            return
        mode, pos = self._status(cur["alias"])
        now = time.monotonic()
        if pos != cur["last_pos"]:
            cur["last_pos"] = pos
            cur["last_move"] = now
        if mode == "stopped" or mode == "error":
            token, length = cur["token"], cur["len"]
            self._close(cur["alias"])
            self._cur = None
            if pos >= length - 400 or mode == "stopped" and pos == 0 and length < 400:
                self._emit("ended", token=token)
            else:
                self._emit("error", token=token, msg="Playback was interrupted.", pos=pos)
            return
        if mode == "playing" and now - cur["last_move"] > STALL_AFTER:
            token = cur["token"]
            self._close(cur["alias"])
            self._cur = None
            self._emit("error", token=token, msg="The stream stalled. Check your connection.", pos=pos)
            return
        self._emit("progress", token=cur["token"], pos=pos, len=cur["len"],
                   buffering=(mode != "playing" or now - cur["last_move"] > 1.5))

    def _run(self):
        while True:
            try:
                cmd = self._q.get(timeout=POLL if (self._cur and not self._cur["paused"]) else None)
            except queue.Empty:
                cmd = None
            try:
                if cmd is None:
                    self._poll()
                    continue
                kind = cmd[0]
                if kind == "quit":
                    self._close_all()
                    return
                if kind == "play":
                    self._do_play(*cmd[1:])
                elif kind == "stop":
                    self._close_all()
                    self._emit("stopped")
                elif kind == "pause" and self._cur and not self._cur["paused"]:
                    self._mci.send(f"pause {self._cur['alias']}")
                    self._cur["paused"] = True
                    _, pos = self._status(self._cur["alias"])
                    self._emit("paused", token=self._cur["token"], pos=pos, len=self._cur["len"])
                elif kind == "resume" and self._cur and self._cur["paused"]:
                    self._mci.send(f"resume {self._cur['alias']}")
                    self._cur["paused"] = False
                    self._cur["last_move"] = time.monotonic()
                    self._emit("playing", token=self._cur["token"], pos=self._cur["last_pos"],
                               len=self._cur["len"])
                elif kind == "volume":
                    for a in self._open_aliases:
                        self._mci.send(f"setaudio {a} volume to {int(self.volume * 1000)}")
                elif kind == "speed":
                    for a in self._open_aliases:
                        self._mci.send(f"set {a} speed {int(self.speed * 1000)}")
            except Exception as e:  # never let the engine thread die
                self._close_all()
                self._emit("error", token=None, msg=f"Audio error: {e}")
