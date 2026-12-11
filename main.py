"""Quran for Fenn: entry point, state, navigation, playback logic.

Threading: the official helper runs one main loop. Network calls run on
short-lived worker threads that post {"type": "bg"} messages back; the audio
engine posts {"type": "audio"} messages. Every state change and every draw
happens on the main loop, and all control events go through `on_event`.

Memory: only the surah being read, the surah being played and Al-Fatiha (for
the Bismillah) are kept in memory, with their selected translations and audio
URL lists. Everything else lives in the size-capped disk cache, or online.
"""

import ctypes
import gc
import json
import os
import sys
import threading
import time

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stdin.reconfigure(encoding="utf-8")
except (AttributeError, ValueError):
    pass

import fenn
import api
import arabic_font
import taskbar
import views
from audio import Engine
from store import Store, SPEEDS, REPEATS, SLEEP_MIN, SLEEP_LABELS, PAGE_SIZE

IDLE_TRIM_S = 60          # seconds without a redraw (and not playing) before memory goes back to Windows


def trim_memory():
    """Hands memory the process isn't using back to Windows (the working set Task
    Manager shows). Nothing is freed or lost: pages come back when they're used.
    Returns True when Windows did it."""
    gc.collect()
    try:
        k32 = ctypes.WinDLL("kernel32")
        k32.GetCurrentProcess.restype = ctypes.c_void_p
        k32.K32EmptyWorkingSet.argtypes = [ctypes.c_void_p]
        return bool(k32.K32EmptyWorkingSet(k32.GetCurrentProcess()))
    except (OSError, AttributeError):
        return False


VIEWS = {"home", "read", "listen", "search", "bookmarks", "reciters", "translations",
         "settings", "history", "note"}


class Controller:
    def __init__(self, app):
        self.app = app
        self.store = Store(app)
        st = self.store.settings
        self.cache = api.Cache(os.path.join(app.data_dir, "cache"), api.DEFAULT_CACHE_MB, st["cache"])
        self.client = api.Client(self.cache)
        self.engine = Engine(lambda m: app._inbox.put(m))
        self.engine.volume = st["volume"]
        self.engine.speed = SPEEDS[st["speed"]]

        self.view = "home"
        self.trail = []                      # back stack of views
        self.surahs = None
        self.reciters = None
        self.tr_editions = None
        self.text = {}                       # surah -> {"ayahs", "basmala", "sajda", "source"}
        self.trans = {}                      # (edition, surah) -> [text]
        self.tr_versions = {}                # (QuranEnc edition, surah) -> version of that text
        self.urls = {}                       # (reciter, surah) -> [[url...]]
        self.basmala_text = None
        self.errors = {}
        self.inflight = set()
        self.sent = {}

        last = self.store.library["last_read"]
        self.reader = {"s": last[0] if last else 1, "start": last[1] if last else 1}
        ses = self.store.library["session"]
        self.player = {"s": None, "a": 1, "state": "idle", "token": 0, "pos": 0, "len": 0,
                       "reciter": st["reciter"], "basmala": False, "rep_left": 0,
                       "range": None, "range_on": False, "error": None, "buffering": False,
                       "pending": None, "resume": ses}
        self.sleep_index = 0
        self.sleep_at = None
        self._followed = None                # (surah, ayah) last kept in view
        # Renames the "Go to ayah" box so it clears. Fenn remembers a box's text by id even
        # across plugin restarts, so each run starts from a different number.
        self.jump_gen = int(time.time()) % 1000000
        self.search_state = {"q": "", "status": None, "results": None, "error": "", "token": 0}
        self.reciter_query = ""
        self.home_query = ""
        self.listen_more = False
        self.surfaces = {"taskbar": False, "popup": False, "preview": False}   # Fenn's taskbar state
        self.last_active = time.monotonic()   # last redraw; see idle_trim()
        self.trimmed = False
        self.font = arabic_font.Renderer()
        self.font.use(st["arabic_font"])
        self.note_target = (1, 1)
        self.note_draft = ""
        self.last_progress_draw = 0.0
        self._stamp = self._files_stamp()
        self._stamp_checked = time.monotonic()

    # Lookups used by views ----------------------------------------------------------

    def surah(self, n):
        return self.surahs[n - 1] if self.surahs and 1 <= n <= 114 else None

    def reciter(self, rid):
        for r in self.reciters or []:
            if r["id"] == rid:
                return r
        return None

    def text_meta(self, s):
        return self.text.get(s) or {}

    def edition_name(self, ed):
        for e in self.tr_editions or []:
            if e["id"] == ed:
                return e["name"]
        return ed

    def active_translations(self, s):
        return [self.trans.get((ed, s)) for ed in self.store.settings["translations"]]

    def translation_errors(self, s):
        return [(self.edition_name(ed), self.errors[f"tr:{ed}:{s}"])
                for ed in self.store.settings["translations"] if self.errors.get(f"tr:{ed}:{s}")]

    def quranenc_credits(self, s):
        """The credit QuranEnc asks for, one per chosen translation of theirs."""
        out = []
        for ed in self.store.settings["translations"]:
            if ed.startswith("qe:") and (ed, s) in self.tr_versions:
                out.append(f"Source: QuranEnc.com · {self.edition_name(ed)} · version {self.tr_versions[(ed, s)]}")
        return out

    def search_edition(self):
        # QuranEnc has no search here, so search uses the first translation that has one.
        trs = [t for t in self.store.settings["translations"] if not t.startswith("qe:")]
        return trs[0] if trs else "en.sahih"

    def attribution(self, s):
        data = self.text.get(s) or {}
        parts = ["Arabic: " + data.get("source", "Tanzil Uthmani")]
        if self.store.settings["show_translation"]:
            tanzil = [self.edition_name(e) for e in self.store.settings["translations"] if not e.startswith("qe:")]
            if tanzil:
                parts.append("Translation: " + ", ".join(tanzil) + " (Tanzil.net via AlQuran Cloud)")
            parts += self.quranenc_credits(s)
        return " · ".join(parts)

    def font_choices(self):
        """[(label, face)] for the settings chips: up to four installed Quran fonts, then Segoe UI."""
        return [(f[0], f[1]) for f in arabic_font.available()[:4]] + [("Segoe UI", "system")]

    def font_face(self):
        return self.font.face or "system"

    def sleep_label(self):
        if self.sleep_index == 0:
            return None
        if SLEEP_MIN[self.sleep_index] == -1:
            return "Sleep at surah end"
        if self.sleep_at:
            left = max(0, int((self.sleep_at - time.monotonic()) // 60) + 1)
            return f"Sleep in {left}m"
        return None

    # Background work -----------------------------------------------------------------

    def bg(self, key, fn):
        if key in self.inflight:
            return
        self.inflight.add(key)
        self.errors.pop(key, None)

        def work():
            try:
                msg = {"type": "bg", "key": key, "data": fn()}
            except api.ApiError as e:
                msg = {"type": "bg", "key": key, "error": str(e)}
            except Exception as e:
                msg = {"type": "bg", "key": key, "error": f"Unexpected error: {e}"}
            self.app._inbox.put(msg)
        threading.Thread(target=work, daemon=True).start()

    def on_bg(self, msg):
        key = msg["key"]
        self.inflight.discard(key)
        if "error" in msg:
            self.errors[key] = msg["error"]
            if key.startswith("au:") and self.player["pending"]:
                self.player["pending"] = None
                self._player_error(msg["error"])
            if key == "search":
                self.search_state.update(status="error", error=msg["error"])
            self.draw()
            return
        data = msg["data"]
        if key == "surahs":
            self.surahs = data
        elif key == "reciters":
            self.reciters = data
        elif key == "tr-editions":
            self.tr_editions = data
            valid = {e["id"] for e in data}
            st = self.store.settings
            # Only drop a choice when its provider's list arrived without it.
            got = {e.startswith("qe:") for e in valid}
            kept = [t for t in st["translations"] if t in valid or t.startswith("qe:") not in got]
            if kept != st["translations"]:
                st["translations"] = kept
                self.store.save_settings()
        elif key.startswith("text:"):
            s = int(key.split(":")[1])
            self.text[s] = data
            if s == 1:
                self.basmala_text = data["ayahs"][0]
            self._trim_memory()
        elif key.startswith("tr:"):
            ed, s = key[3:].rsplit(":", 1)
            if isinstance(data, dict):
                self.tr_versions[(ed, int(s))] = data["version"]
                data = data["ayahs"]
            self.trans[(ed, int(s))] = data
            self._trim_memory()
        elif key.startswith("au:"):
            _, rid_a, rid_b, s = key.split(":")
            self.urls[(f"{rid_a}:{rid_b}", int(s))] = data
            self._trim_memory()
            if self.player["pending"]:
                pend = self.player["pending"]
                self.player["pending"] = None
                self._start_audio(*pend)
        elif key == "search":
            tok, res = data
            if tok == self.search_state["token"]:
                self.search_state.update(status="done", results=res)
        self.draw()

    def ensure_text(self, s):
        if s not in self.text and f"text:{s}" not in self.inflight:
            self.bg(f"text:{s}", lambda: self.client.surah_text(s))
        if self.basmala_text is None and 1 not in self.text:
            self.bg("text:1", lambda: self.client.surah_text(1))
        if self.store.settings["show_translation"] and self.store.settings["translations"]:
            self.ensure_editions()          # translator names for the credit lines
            for ed in self.store.settings["translations"]:
                if (ed, s) not in self.trans:
                    self.bg(f"tr:{ed}:{s}", lambda ed=ed: self.client.translation(s, ed))

    def ensure_surahs(self):
        if self.surahs is None:
            self.bg("surahs", self.client.surahs)

    def ensure_reciters(self):
        if self.reciters is None:
            self.bg("reciters", self.client.reciters)

    def ensure_editions(self):
        if self.tr_editions is None:
            self.bg("tr-editions", self.client.translation_editions)

    def _trim_memory(self):
        keep = {self.reader["s"], self.player["s"] or 0, 1}
        for s in [k for k in self.text if k not in keep]:
            del self.text[s]
        for k in [k for k in self.trans if k[1] not in keep]:
            del self.trans[k]
        rid = self.player["reciter"]
        for k in [k for k in self.urls if k[1] not in keep or k[0] != rid]:
            del self.urls[k]

    # Navigation ----------------------------------------------------------------------

    def go(self, view, push=True):
        if view not in VIEWS:
            return
        if push and view != self.view:
            self.trail = (self.trail + [self.view])[-12:]
        self.view = view
        if view == "read":
            self.ensure_text(self.reader["s"])
        elif view == "listen" and self.player["s"]:
            self.ensure_text(self.player["s"])
        elif view == "reciters":
            self.ensure_reciters()
        elif view == "translations":
            self.ensure_editions()
        elif view == "settings":
            self.ensure_editions()
            self.ensure_reciters()
        self.draw()

    def back(self):
        self.view = self.trail.pop() if self.trail else "home"
        self.draw()

    def _page_start(self, a):
        return ((max(1, a) - 1) // PAGE_SIZE) * PAGE_SIZE + 1

    def open_surah(self, s, a=1):
        if not 1 <= s <= 114:
            return
        self.reader = {"s": s, "start": max(1, a)}       # the chosen ayah opens at the top
        self.store.mark_read(s, self.reader["start"])
        self._trim_memory()
        self.go("read")

    # Playback ------------------------------------------------------------------------

    def ayah_count(self, s):
        meta = self.surah(s)
        if meta:
            return meta["ayahs"]
        if s in self.text:
            return len(self.text[s]["ayahs"])
        return None

    def play(self, s, a, allow_basmala=True, forced=True):
        """Start reciting surah s from ayah a (with the Bismillah first when it applies)."""
        p = self.player
        rid = self.store.settings["reciter"]
        p.update(s=s, a=a, reciter=rid, state="loading", pos=0, len=0, error=None,
                 rep_left=max(0, REPEATS[self.store.settings["repeat"]]), buffering=False, resume=None)
        if p["range_on"] and p["range"] and not (p["range"][0] <= a <= p["range"][1]):
            p["range_on"] = False
        basmala = (allow_basmala and a == 1 and s not in (1, 9) and self.store.settings["basmala_audio"])
        p["basmala"] = basmala
        self.ensure_text(s)
        self.ensure_reciters()          # for the reciter's name in the taskbar popup and tile
        self._trim_memory()
        self._start_audio(s, a, basmala)
        self._follow(forced)
        self.draw()

    def _start_audio(self, s, a, basmala):
        p = self.player
        rid = p["reciter"]
        need = [(rid, s)] + ([(rid, 1)] if basmala else [])
        for key in need:
            if key not in self.urls:
                p["pending"] = (s, a, basmala)
                self.bg(f"au:{key[0]}:{key[1]}", lambda key=key: self.client.audio_urls(*key))
                return
        urls = self.urls[(rid, s)]
        count = self.ayah_count(s) or len(urls)
        if len(urls) < count or a > len(urls):
            self._player_error("This reciter's audio for this surah is incomplete.")
            return
        cur = self.urls[(rid, 1)][0] if basmala else urls[a - 1]
        nxt = self._predict_next(s, a, basmala)
        nxt_urls = None
        if nxt and (rid, nxt[0]) in self.urls and nxt[1] <= len(self.urls[(rid, nxt[0])]):
            nxt_urls = self.urls[(rid, nxt[0])][nxt[1] - 1]
        p["token"] += 1
        p["state"] = "loading"
        self.engine.play(p["token"], cur, nxt_urls)

    def _predict_next(self, s, a, basmala):
        """The ayah most likely to play next, so the engine can open it ahead."""
        if basmala:
            return (s, a)
        st = self.store.settings
        if REPEATS[st["repeat"]] != 0 and self.player["rep_left"] != 0:
            return (s, a)
        rng = self.player["range"] if self.player["range_on"] else None
        if rng and a >= rng[1]:
            return (s, rng[0])
        if not st["continuous"]:
            return None
        count = self.ayah_count(s) or 0
        if a < count:
            return (s, a + 1)
        return None

    def _player_error(self, msg):
        self.player.update(state="error", error=msg, buffering=False)
        self.draw()

    def on_audio(self, m):
        p = self.player
        ev = m["ev"]
        if ev == "stopped":
            return
        if m.get("token") not in (None, p["token"]):
            return                                   # from an earlier verse
        if ev == "loading":
            p["state"] = "loading"
        elif ev == "playing":
            p.update(state="playing", pos=m.get("pos", 0), len=m.get("len", 0), buffering=False)
            if not p["basmala"]:
                self.store.mark_played(p["s"], p["a"], p["reciter"])
        elif ev == "paused":
            p.update(state="paused", pos=m.get("pos", p["pos"]))
        elif ev == "progress":
            p.update(pos=m["pos"], len=m["len"], buffering=m.get("buffering", False))
            if p["state"] == "loading":
                p["state"] = "playing"
            now = time.monotonic()
            if now - self.last_progress_draw < 0.9:
                return
            self.last_progress_draw = now
        elif ev == "ended":
            self._advance()
            return
        elif ev == "error":
            p["resume_pos"] = m.get("pos", 0)
            self._player_error(m.get("msg") or "Playback stopped.")
            return
        self.draw()

    def _advance(self):
        p = self.player
        st = self.store.settings
        s, a = p["s"], p["a"]
        if p["basmala"]:
            p["basmala"] = False
            self._continue(s, a)
            return
        reps = REPEATS[st["repeat"]]
        if reps == -1 or p["rep_left"] > 0:
            if reps != -1:
                p["rep_left"] -= 1
            self._continue(s, a, keep_reps=True)
            return
        rng = p["range"] if p["range_on"] else None
        if rng and a >= rng[1]:
            self._continue(s, rng[0])
            return
        if not st["continuous"]:
            self._halt()
            return
        count = self.ayah_count(s) or 0
        if a < count:
            self._continue(s, a + 1)
            return
        # End of the surah.
        if SLEEP_MIN[self.sleep_index] == -1:
            self.sleep_index = 0
            self._halt("Sleep timer: stopped at the end of the surah.")
            return
        if st["auto_next_surah"] and s < 114:
            self.play(s + 1, 1, forced=False)      # the page only follows if it was following
            return
        self._halt()

    def _continue(self, s, a, keep_reps=False):
        p = self.player
        p.update(s=s, a=a, pos=0, len=0)
        if not keep_reps:
            p["rep_left"] = max(0, REPEATS[self.store.settings["repeat"]])
        self._start_audio(s, a, p["basmala"])
        self._follow()
        self.draw()

    def _halt(self, notice=None):
        self.engine.stop()
        self.player.update(state="idle", pos=0, len=0, buffering=False, basmala=False,
                           error=notice)
        self.draw()

    def _follow(self, forced=False):
        """Keeps the reading page on the ayah being recited.

        Pressing play always brings the page to that ayah (forced). After that the
        page only follows while the previously recited ayah is still on it: once
        you page, jump or open another surah to read, it leaves you there.
        """
        p = self.player
        prev, self._followed = self._followed, (p["s"], p["a"])
        if not self.store.settings["follow"] or not p["s"]:
            return
        r = self.reader
        if not forced and (prev is None or r["s"] != prev[0]
                           or not r["start"] <= prev[1] < r["start"] + PAGE_SIZE):
            return
        if r["s"] != p["s"]:
            if self.view == "read" or not forced:
                self.reader = {"s": p["s"], "start": 1}
                self.ensure_text(p["s"])
            else:
                return
        start = self.reader["start"]
        if not start <= p["a"] < start + PAGE_SIZE:
            # Put the recited ayah at the top of the page (a new scroll id resets the scroll).
            self.reader["start"] = p["a"]

    def toggle_play(self):
        p = self.player
        if p["state"] in ("playing", "loading"):
            self.engine.pause()
            if p["state"] == "loading":
                self.engine.stop()
                p["state"] = "idle"
        elif p["state"] == "paused":
            self.engine.resume()
        elif p["s"]:
            self.play(p["s"], p["a"], allow_basmala=p["basmala"])
            return
        elif p.get("resume"):
            ses = p["resume"]
            self.store.settings["reciter"] = ses["reciter"]
            self.play(ses["s"], ses["a"], allow_basmala=False)
            return
        else:
            self.play(self.reader["s"], self.reader["start"])
            return
        self.draw()

    def step(self, delta):
        p = self.player
        if not p["s"]:
            s, a = self.reader["s"], self.reader["start"]
            self.play(s, a)
            return
        s, a = p["s"], p["a"] + (0 if p["basmala"] and delta > 0 else delta)
        count = self.ayah_count(s) or 1
        if a < 1:
            if s > 1:
                s -= 1
                a = self.ayah_count(s) or 1
            else:
                a = 1
        elif a > count:
            if s < 114:
                s, a = s + 1, 1
            else:
                a = count
        self.play(s, a, allow_basmala=False)

    def retry(self):
        p = self.player
        if not p["s"]:
            return
        pos = p.pop("resume_pos", 0) or 0
        p.update(state="loading", error=None)
        rid = p["reciter"]
        if (rid, p["s"]) in self.urls and not p["basmala"]:
            urls = self.urls[(rid, p["s"])]
            p["token"] += 1
            self.engine.play(p["token"], urls[p["a"] - 1], None, start_ms=pos)
        else:
            self._start_audio(p["s"], p["a"], p["basmala"])
        self.draw()

    def tick(self):
        """Once a second: the sleep timer and the countdown shown with it."""
        if self.files_changed():
            return self.restart_for_update()
        if self.sleep_at and time.monotonic() >= self.sleep_at:
            self.sleep_at = None
            self.sleep_index = 0
            if self.player["state"] in ("playing", "loading"):
                self.engine.pause()
                self.player["error"] = "Sleep timer: paused."
            self.draw()
        elif self.sleep_at and int(self.sleep_at - time.monotonic()) % 60 == 0:
            self.draw()
        self.idle_trim()

    def idle_trim(self, now=None):
        """Once per idle spell: after IDLE_TRIM_S seconds without a redraw while not
        playing, give unused memory back to Windows (about 30-38 MB down to 15-20 MB)."""
        now = time.monotonic() if now is None else now
        if (self.trimmed or self.player["state"] in ("playing", "loading")
                or now - self.last_active < IDLE_TRIM_S):
            return False
        self.trimmed = True
        return trim_memory()

    # Events --------------------------------------------------------------------------

    def on_event(self, e):
        eid = e.get("id", "")
        kind = e.get("kind")
        val = e.get("value")
        st = self.store.settings
        parts = eid.split(":")
        head = parts[0]

        if eid == "keys":
            return self.on_key(val or {})
        if head == "nav":
            target = parts[1]
            if target == "back":
                return self.back()
            if target == "home":
                self.trail = []
                self.ensure_surahs()
            return self.go({"bookmarks": "bookmarks"}.get(target, target))
        if head in ("s", "fs", "qs") and len(parts) == 2:
            return self.open_surah(int(parts[1]))
        if head == "go":
            s, a = int(parts[1]), int(parts[2])
            return self.open_surah(s, a)
        if head == "playfrom":
            return self.play(int(parts[1]), int(parts[2]), allow_basmala=False)
        if eid == "resume":
            return self.toggle_play()
        if head == "play":
            s, a = int(parts[1]), int(parts[2])
            p = self.player
            if p["s"] == s and p["a"] == a and p["state"] in ("playing", "loading", "paused") and not p["basmala"]:
                return self.toggle_play()
            return self.play(s, a, allow_basmala=(a == 1))
        if head == "bm":
            self.store.toggle_bookmark(int(parts[1]), int(parts[2]))
            return self.draw()
        if head == "note" and len(parts) == 3 and parts[1].isdigit():
            self.note_target = (int(parts[1]), int(parts[2]))
            self.note_draft = self.store.note(*self.note_target)
            return self.go("note")
        if eid == "note:text":
            self.note_draft = val or ""
            if kind == "submit":
                self.store.set_note(*self.note_target, self.note_draft)
                return self.back()
            return
        if eid == "note:save":
            self.store.set_note(*self.note_target, self.note_draft)
            return self.back()
        if eid == "note:delete":
            self.store.set_note(*self.note_target, "")
            self.note_draft = ""
            return self.back()
        if head == "fav":
            if kind not in (None, "click"):          # the star is a canvas: only clicks toggle it
                return
            self.store.toggle_fav_surah(int(parts[1]))
            return self.draw()
        if head == "page":
            total = self.ayah_count(self.reader["s"]) or 1
            start = self.reader["start"]
            if parts[1] == "next":
                start = min(total, start + PAGE_SIZE)
            else:
                start = max(1, start - PAGE_SIZE)
            if start != self.reader["start"]:
                self.reader["start"] = start
                self.store.mark_read(self.reader["s"], start)
            return self.draw()
        if head == "jump" and kind == "submit":
            # Fenn keeps a text box's contents after Enter; a new id gives an empty box.
            self.jump_gen += 1
            try:
                a = int(str(val).strip())
            except ValueError:
                return self.draw()
            total = self.ayah_count(self.reader["s"]) or 1
            if 1 <= a <= total:
                self.reader["start"] = a
                self.store.mark_read(self.reader["s"], a)
            return self.draw()
        if head == "plring":                         # the ring button is a canvas: only clicks count
            if kind not in (None, "click"):
                return
            return self.retry() if parts[1] == "retry" else self.toggle_play()
        if head == "pl":
            action = parts[1]
            if action == "toggle":
                return self.toggle_play()
            if action == "prev":
                return self.step(-1)
            if action == "next":
                return self.step(1)
            if action == "stop":
                return self._halt()
            if action == "retry":
                return self.retry()
            if action == "surah":
                return self.play(self.reader["s"], 1)
        if head == "retry":
            key = eid[len("retry:"):]
            self.errors.pop(key, None)
            if key == "surahs":
                self.ensure_surahs()
            elif key == "reciters":
                self.ensure_reciters()
            elif key == "tr-editions":
                self.ensure_editions()
            elif key.startswith("text:") or key.startswith("tr:"):
                self.ensure_text(int(key.split(":")[-1]))
            return self.draw()
        if head == "rec":
            rid = eid[4:]
            st["reciter"] = rid
            self.store.save_settings()
            p = self.player
            if p["s"] and p["state"] in ("playing", "loading", "paused"):
                self.play(p["s"], p["a"], allow_basmala=False, forced=False)
            return self.draw()
        if eid == "rfav":
            self.store.toggle_fav_reciter(st["reciter"])
            return self.draw()
        if eid == "rq":
            self.reciter_query = val or ""
            return self.draw()
        if head == "tr":
            ed = eid[3:]
            chosen = st["translations"]
            if val and ed not in chosen and len(chosen) < 4:
                chosen.append(ed)
            elif not val and ed in chosen:
                chosen.remove(ed)
            self.store.save_settings()
            self.ensure_text(self.reader["s"])
            return self.draw()
        if eid == "hq":
            self.home_query = val or ""
            if kind == "submit":
                return self.home_submit()
            return self.draw()
        if eid == "hq:clear":
            self.home_query = ""
            return self.draw()
        if eid == "hq:search":
            return self.home_submit(full_text=True)
        if head == "bar" or eid == "tile:read":
            return self.on_bar(eid)
        if eid == "listen:more":
            self.listen_more = not self.listen_more
            return self.draw()
        if eid == "q":
            sr = self.search_state
            sr["q"] = val or ""
            if kind == "submit":
                return self.run_search()
            sr.update(status=None, results=None)
            return self.draw()
        if eid == "search:go":
            return self.run_search()
        if head == "set":
            return self.on_setting(parts[1], kind, val)
        if head == "range":
            return self.on_range(parts[1], kind, val)
        if eid == "cache:clear":
            self.cache.clear()
            return self.draw()
        if eid == "data:open":
            return self.app.open(self.app.data_dir)
        if eid == "hist:clear":
            self.store.clear_history()
            return self.draw()

    def on_key(self, v):
        key = v.get("key")
        if key == "Space":
            self.toggle_play()
        elif key == "Right":
            self.step(1)
        elif key == "Left":
            self.step(-1)
        elif key == "B":
            p = self.player
            if self.view == "listen" and p["s"]:
                self.store.toggle_bookmark(p["s"], p["a"])
            else:
                self.store.toggle_bookmark(self.reader["s"], self.reader["start"])
            self.draw()
        elif key == "Escape":
            self.back()

    def on_setting(self, name, kind, val):
        st = self.store.settings
        if name in ("arabic_size", "spacing", "speed", "repeat") and isinstance(val, dict):
            st[name] = int(val["index"])
            if name == "speed":
                self.engine.set_speed(SPEEDS[st["speed"]])
            if name == "repeat":
                self.player["rep_left"] = max(0, REPEATS[st["repeat"]])
        elif name == "volume":
            st["volume"] = float(val)
            self.engine.set_volume(st["volume"])
            if kind != "commit":
                return                      # save once the slider is let go
        elif name == "arabic_font" and isinstance(val, dict):
            fonts = self.font_choices()
            i = int(val.get("index", -1))
            if 0 <= i < len(fonts):
                st["arabic_font"] = fonts[i][1]
                self.font.use(st["arabic_font"])
        elif name == "sleep" and isinstance(val, dict):
            self.sleep_index = int(val["index"])
            mins = SLEEP_MIN[self.sleep_index]
            self.sleep_at = time.monotonic() + mins * 60 if mins > 0 else None
            return self.draw()
        elif name in ("show_translation", "continuous", "auto_next_surah", "basmala_audio", "follow", "cache",
                      "notch", "taskbar"):
            st[name] = bool(val)
            if name == "cache":
                self.cache.enabled = st["cache"]
                if not st["cache"]:
                    self.cache.clear()
            if name == "show_translation" and val:
                self.ensure_text(self.reader["s"])
        self.store.save_settings()
        log = getattr(self.app, "log", None)
        if log:
            log(f"Quran: setting {name} = {st.get(name)!r}")
        self.draw()

    def on_range(self, name, kind, val):
        p = self.player
        s = p["s"] or self.reader["s"]
        total = self.ayah_count(s) or 286
        rng = list(p.get("range") or [p["a"], p["a"]])
        if name == "on":
            p["range_on"] = bool(val)
            p["range"] = rng
            if val and p["s"] and not rng[0] <= p["a"] <= rng[1]:
                self.play(p["s"], rng[0], allow_basmala=False)
                return
        elif name in ("from", "to") and kind == "submit":
            try:
                n = int(str(val).strip())
            except ValueError:
                return self.draw()
            n = max(1, min(total, n))
            rng[0 if name == "from" else 1] = n
            if rng[0] > rng[1]:
                rng = [rng[1], rng[0]]
            p["range"] = rng
        self.draw()

    def on_bar(self, eid):
        """Taskbar menu, popup and tile buttons that open the notch."""
        if eid == "bar:hide":
            self.store.settings["taskbar"] = False
            self.store.save_settings()
            fenn.emit({"type": "close_popup"})
            return self.draw()
        fenn.emit({"type": "close_popup"})
        if eid in ("bar:read", "tile:read") and self.player["s"]:
            self.open_surah(self.player["s"], max(1, self.player["a"] or 1))
        elif eid in ("bar:read", "tile:read") and self.store.library["last_read"]:
            s, a = self.store.library["last_read"]
            self.open_surah(s, a)
        elif eid == "bar:listen" and self.player["s"]:
            self.go("listen")
        self.app.show()

    def on_surface(self, msg):
        t = msg.get("type")
        if t == "hello":
            self.surfaces["taskbar"] = bool(msg.get("taskbar", False))
        elif t == "taskbar":
            self.surfaces["taskbar"] = bool(msg.get("on"))
        elif t.startswith(("popup_", "preview_")):
            self.surfaces[t.split("_")[0]] = t.endswith("_open")
            if t in ("popup_open", "preview_open"):
                self.ensure_surahs()
                if self.player["s"]:
                    self.ensure_text(self.player["s"])
        self.draw()

    def draw_extras(self):
        """The notch badge and, when Fenn's taskbar is on, the bar item, preview and popup.
        Preview and popup are sent once at start (so Fenn knows hover and click open
        them), then only while they are visible."""
        b = taskbar.badge(self)
        self._send("badge", {"type": "badge", "badge": b})
        self._send("active", {"type": "active", "active": b is not None and self.player["state"] == "playing"})
        if not self.surfaces["taskbar"]:
            return
        if not self.store.settings["taskbar"]:
            self._send("bar", {"type": "bar", "segments": []})       # nothing to show: off the bar
            return
        self._send("bar", taskbar.bar(self))
        if self.surfaces["preview"] or "preview" not in self.sent:
            self._send("preview", {"type": "preview", "view": taskbar.preview(self)})
        if self.surfaces["popup"] or "popup" not in self.sent:
            view, title = taskbar.popup(self)
            self._send("popup", {"type": "popup", "view": view, "title": title})

    def home_submit(self, full_text=False):
        """Enter in Home's search box: open a reference or a single matching surah,
        otherwise search the Quran text."""
        q = self.home_query.strip()
        if not q:
            return self.draw()
        if not full_text:
            ref = api.parse_ref(q, self.surahs)
            if ref:
                return self.open_surah(ref[0], ref[1] or 1)
            names = api.find_surahs(self.surahs or [], q)
            if len(names) == 1:
                return self.open_surah(names[0]["n"])
        self.search_state["q"] = q
        self.go("search")
        return self.run_search()

    def run_search(self):
        sr = self.search_state
        q = sr["q"].strip()
        if len(q) < 2 or api.parse_ref(q):
            return self.draw()
        sr["token"] += 1
        tok = sr["token"]
        sr.update(status="loading", results=None, error="")
        ed = self.search_edition()
        self.inflight.discard("search")
        self.bg("search", lambda: (tok, self.client.search_text(q, ed)))
        self.draw()

    # Drawing -------------------------------------------------------------------------

    def _send(self, surface, message):
        raw = json.dumps(message, sort_keys=True, ensure_ascii=False)
        if self.sent.get(surface) == raw:
            return
        self.sent[surface] = raw
        fenn.emit(message)

    def draw(self):
        self.last_active, self.trimmed = time.monotonic(), False
        views.configure(self.font, getattr(self.app, "dark", True), getattr(self.app, "accent", None))
        self._send("tile", {"type": "tile", "view": views.tile(self)})
        self.draw_extras()
        if not self.app.page_open:
            if "page" not in self.sent:
                # A page must exist so a tile click opens it; it is filled when shown.
                self._send("page", {"type": "page", "view": fenn.text(" "), "actions": views.PAGE_ACTIONS})
            return
        builder = {
            "home": views.home, "read": views.reader, "listen": views.listen,
            "search": views.search, "bookmarks": views.bookmarks, "reciters": views.reciters,
            "translations": views.translations, "settings": views.settings,
            "note": views.note_editor,
        }.get(self.view)
        view = views.history(self, time.time()) if self.view == "history" else builder(self)
        self._send("page", {"type": "page", "view": view, "actions": views.PAGE_ACTIONS})

    def on_page_open(self, _msg):
        """Fetches only what the screen being shown needs; the rest loads when opened."""
        self.ensure_surahs()
        if self.basmala_text is None and 1 not in self.text and "text:1" not in self.inflight:
            self.bg("text:1", lambda: self.client.surah_text(1))   # the Bismillah, for headers and the font preview
        if self.view == "read":
            self.ensure_text(self.reader["s"])
            if self.store.settings["show_translation"]:
                self.ensure_editions()  # translator names for the attribution line
        if self.player["s"] or self.store.library["session"]:
            self.ensure_reciters()      # the reciter's name in the player and on Home
        self.draw()

    # Updates ---------------------------------------------------------------------------

    def _files_stamp(self):
        stamp = 0.0
        for name in ("main.py", "views.py", "api.py", "audio.py", "store.py", "arabic_font.py", "taskbar.py", "fenn.py",
                     "plugin.toml"):
            try:
                stamp = max(stamp, os.path.getmtime(os.path.join(_HERE, name)))
            except OSError:
                pass
        return stamp

    def files_changed(self):
        """True when the plugin's files were replaced (an update was copied in)."""
        now = time.monotonic()
        if now - self._stamp_checked < 3:
            return False
        self._stamp_checked = now
        return self._files_stamp() > self._stamp

    def restart_for_update(self):
        # Fenn starts a plugin again about 2 s after it exits, now with the new files.
        self.app.log("Quran: files updated, restarting to load them")
        self.engine.shutdown()
        self.app.stop()

    def shutdown(self, _msg=None):
        self.engine.shutdown()


def main():
    app = fenn.Plugin()
    c = Controller(app)
    app.on_message("event")(c.on_event)
    app.on_message("bg")(c.on_bg)
    app.on_message("audio")(c.on_audio)
    app.on_message("page_open")(c.on_page_open)
    app.on_message("theme")(lambda m: c.draw())
    for t in ("hello", "taskbar", "popup_open", "popup_close", "preview_open", "preview_close"):
        app.on_message(t)(c.on_surface)
    app.on_message("layout")(lambda m: c.draw())
    app.on_message("hotkey")(lambda m: app.show())
    app.on_message("shutdown")(c.shutdown)
    app.every(1.0, c.tick)
    c.ensure_surahs()
    c.draw()
    app.run()
    c.engine.shutdown()


if __name__ == "__main__":
    main()
