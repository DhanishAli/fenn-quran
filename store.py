"""Everything the plugin remembers, kept in Fenn's plugin data folder
(%APPDATA%\\fenn\\plugin-data\\quran) as two small JSON files:

  settings.json   display, audio and cache preferences
  library.json    bookmarks with notes, favourites, last-read position,
                  last listening session and the recent/history lists

Every value read from disk is validated, so a hand-edited or corrupt file
falls back to defaults instead of breaking the plugin.
"""

import time

ARABIC_SIZES = ["body", "title", "big", "huge"]
ARABIC_SIZE_LABELS = ["S", "M", "L", "XL"]
SPACINGS = ["Compact", "Comfortable", "Airy"]
SPEEDS = [0.75, 1.0, 1.25, 1.5]
SPEED_LABELS = ["0.75×", "1×", "1.25×", "1.5×"]
REPEATS = [0, 1, 2, 4, -1]                  # extra plays of each ayah; -1 = forever
REPEAT_LABELS = ["Off", "2×", "3×", "5×", "∞"]
SLEEP_MIN = [0, 15, 30, 60, -1]             # -1 = at the end of the surah
SLEEP_LABELS = ["Off", "15m", "30m", "60m", "Surah end"]
PAGE_SIZE = 10                              # ayahs per reading page
MAX_RECENT = 12
MAX_HISTORY = 40

DEFAULT_SETTINGS = {
    "arabic_size": 1,
    "spacing": 1,
    "show_translation": True,
    "translations": ["en.sahih"],
    "reciter": "aq:ar.alafasy",
    "fav_reciters": [],
    "volume": 0.8,
    "speed": 1,
    "repeat": 0,
    "continuous": True,
    "auto_next_surah": True,
    "basmala_audio": True,
    "follow": True,
    "cache": True,
    "arabic_font": "auto",
    "notch": True,               # the playing ring in Fenn's notch pill
    "taskbar": True,             # the item on Fenn's taskbar       # "auto" (best installed Quran font), "system" (Segoe UI) or a face name
}


def _int_in(v, lo, hi, default):
    return v if isinstance(v, int) and not isinstance(v, bool) and lo <= v <= hi else default


def _ref(v):
    """A validated [surah, ayah] or None (ayah upper bound is checked by callers)."""
    if (isinstance(v, (list, tuple)) and len(v) == 2 and all(isinstance(x, int) for x in v)
            and 1 <= v[0] <= 114 and 1 <= v[1] <= 286):
        return [v[0], v[1]]
    return None


def clean_settings(raw):
    s = dict(DEFAULT_SETTINGS)
    if not isinstance(raw, dict):
        return s
    s["arabic_size"] = _int_in(raw.get("arabic_size"), 0, len(ARABIC_SIZES) - 1, s["arabic_size"])
    s["spacing"] = _int_in(raw.get("spacing"), 0, len(SPACINGS) - 1, s["spacing"])
    s["speed"] = _int_in(raw.get("speed"), 0, len(SPEEDS) - 1, s["speed"])
    s["repeat"] = _int_in(raw.get("repeat"), 0, len(REPEATS) - 1, s["repeat"])
    for k in ("show_translation", "continuous", "auto_next_surah", "basmala_audio", "follow", "cache",
              "notch", "taskbar"):
        if isinstance(raw.get(k), bool):
            s[k] = raw[k]
    tr = raw.get("translations")
    if isinstance(tr, list):
        s["translations"] = [t for t in tr if isinstance(t, str) and 0 < len(t) < 60][:4]
    if isinstance(raw.get("reciter"), str) and raw["reciter"][:3] in ("aq:", "qc:", "ea:"):
        s["reciter"] = raw["reciter"]
    fav = raw.get("fav_reciters")
    if isinstance(fav, list):
        s["fav_reciters"] = [f for f in fav if isinstance(f, str)][:50]
    f = raw.get("arabic_font")
    if isinstance(f, str) and 0 < len(f) <= 60:
        s["arabic_font"] = f
    v = raw.get("volume")
    if isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v <= 1:
        s["volume"] = float(v)
    return s


def clean_library(raw):
    lib = {"bookmarks": {}, "fav_surahs": [], "last_read": None, "session": None,
           "recent_read": [], "recent_played": [], "history": []}
    if not isinstance(raw, dict):
        return lib
    bm = raw.get("bookmarks")
    if isinstance(bm, dict):
        for key, val in bm.items():
            parts = key.split(":") if isinstance(key, str) else []
            if len(parts) == 2 and all(p.isdigit() for p in parts) and _ref([int(p) for p in parts]):
                val = val if isinstance(val, dict) else {}
                note = val.get("note") if isinstance(val.get("note"), str) else ""
                t = val.get("t") if isinstance(val.get("t"), (int, float)) else 0
                lib["bookmarks"][key] = {"note": note[:2000], "t": t}
    fav = raw.get("fav_surahs")
    if isinstance(fav, list):
        lib["fav_surahs"] = sorted({f for f in fav if isinstance(f, int) and 1 <= f <= 114})
    lib["last_read"] = _ref(raw.get("last_read"))
    ses = raw.get("session")
    if isinstance(ses, dict) and _ref([ses.get("s"), ses.get("a")]) and isinstance(ses.get("reciter"), str):
        lib["session"] = {"s": ses["s"], "a": ses["a"], "reciter": ses["reciter"],
                          "t": ses.get("t") if isinstance(ses.get("t"), (int, float)) else 0}
    for k, limit in (("recent_read", MAX_RECENT), ("recent_played", MAX_RECENT), ("history", MAX_HISTORY)):
        items = raw.get(k)
        if isinstance(items, list):
            good = []
            for it in items:
                if isinstance(it, dict) and _ref([it.get("s"), it.get("a", 1)]):
                    good.append({"s": it["s"], "a": it.get("a", 1),
                                 "t": it.get("t") if isinstance(it.get("t"), (int, float)) else 0,
                                 "kind": it.get("kind") if it.get("kind") in ("read", "play") else "read",
                                 "reciter": it.get("reciter") if isinstance(it.get("reciter"), str) else None})
            lib[k] = good[:limit]
    return lib


class Store:
    def __init__(self, app):
        self.app = app
        self.settings = clean_settings(app.load("settings", None))
        self.library = clean_library(app.load("library", None))

    def save_settings(self):
        self.app.save("settings", self.settings)

    def save_library(self):
        self.app.save("library", self.library)

    # Bookmarks and notes -------------------------------------------------------

    def is_bookmarked(self, s, a):
        return f"{s}:{a}" in self.library["bookmarks"]

    def toggle_bookmark(self, s, a):
        key = f"{s}:{a}"
        bm = self.library["bookmarks"]
        if key in bm:
            del bm[key]
        else:
            bm[key] = {"note": "", "t": time.time()}
        self.save_library()
        return key in bm

    def note(self, s, a):
        return self.library["bookmarks"].get(f"{s}:{a}", {}).get("note", "")

    def set_note(self, s, a, text):
        key = f"{s}:{a}"
        text = (text or "").strip()[:2000]
        entry = self.library["bookmarks"].setdefault(key, {"note": "", "t": time.time()})
        entry["note"] = text
        self.save_library()

    def bookmarks(self):
        """[(s, a, note, t)] newest first."""
        out = []
        for key, val in self.library["bookmarks"].items():
            s, a = (int(p) for p in key.split(":"))
            out.append((s, a, val.get("note", ""), val.get("t", 0)))
        return sorted(out, key=lambda b: -b[3])

    # Favourites ------------------------------------------------------------------

    def toggle_fav_surah(self, n):
        fav = set(self.library["fav_surahs"])
        fav.symmetric_difference_update({n})
        self.library["fav_surahs"] = sorted(fav)
        self.save_library()

    def toggle_fav_reciter(self, rid):
        fav = self.settings["fav_reciters"]
        if rid in fav:
            fav.remove(rid)
        else:
            fav.append(rid)
        self.save_settings()

    # Position and history ----------------------------------------------------------

    def _push(self, key, entry, limit, same):
        items = [it for it in self.library[key] if not same(it)]
        self.library[key] = [entry] + items[: limit - 1]

    def mark_read(self, s, a):
        now = time.time()
        self.library["last_read"] = [s, a]
        self._push("recent_read", {"s": s, "a": a, "t": now, "kind": "read", "reciter": None},
                   MAX_RECENT, lambda it: it["s"] == s)
        hist = self.library["history"]
        if not hist or hist[0]["s"] != s or hist[0]["kind"] != "read":
            self._push("history", {"s": s, "a": a, "t": now, "kind": "read", "reciter": None},
                       MAX_HISTORY, lambda it: False)
        else:
            hist[0].update({"a": a, "t": now})
        self.save_library()

    def mark_played(self, s, a, reciter):
        now = time.time()
        self.library["session"] = {"s": s, "a": a, "reciter": reciter, "t": now}
        first = not self.library["recent_played"] or self.library["recent_played"][0]["s"] != s
        self._push("recent_played", {"s": s, "a": a, "t": now, "kind": "play", "reciter": reciter},
                   MAX_RECENT, lambda it: it["s"] == s)
        hist = self.library["history"]
        if first or not hist or hist[0]["kind"] != "play" or hist[0]["s"] != s:
            self._push("history", {"s": s, "a": a, "t": now, "kind": "play", "reciter": reciter},
                       MAX_HISTORY, lambda it: False)
        else:
            hist[0].update({"a": a, "t": now})
        self.save_library()

    def clear_history(self):
        for k in ("recent_read", "recent_played", "history"):
            self.library[k] = []
        self.save_library()
