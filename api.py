"""Online data: Quran text, translations, reciters, audio URLs and search.

Providers (all free, no key, checked 2026-12-08):
  - AlQuran Cloud  https://alquran.cloud/api        text, translations, audio editions, search
  - Quran.com v4   https://api.quran.com/api/v4     extra reciters (with style), text fallback
  - QuranEnc       https://quranenc.com/en/home#devs_api   more translations, versioned
  - EveryAyah      https://everyayah.com                   one MP3 per ayah, for the reciters in EA_RECITERS

Everything goes through `Client.get_json`, which serialises requests, spaces
them out (rate limits), retries once and keeps a size-capped disk cache. Only
small JSON is fetched and cached; audio is never downloaded here. Nothing in
this module touches plugin state: callers run it on worker threads.
"""

import hashlib
import json
import os
import re
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

UA = "Fenn-Quran/1.0"
AQ = "https://api.alquran.cloud/v1"
QC = "https://api.quran.com/api/v4"
QC_AUDIO = "https://verses.quran.com/"
QE = "https://quranenc.com/api/v1"
EA = "https://everyayah.com/data"
# EveryAyah reciters we offer: folder -> name. One is offered only if EveryAyah's own list still has it.
EA_RECITERS = {"Yasser_Ad-Dussary_128kbps": "Yasser ad-Dussary"}
TEXT_EDITION = "quran-uthmani"          # Tanzil Uthmani text, served by AlQuran Cloud
SEARCH_AR_EDITION = "quran-simple-clean"  # Tanzil text without diacritics, used only to search
DEFAULT_CACHE_MB = 10
MIN_GAP = 0.25                          # seconds between two requests to the same host
TIMEOUT = 15

# Shown in the translation picker. Each id is checked against the provider's live
# edition list before it is offered, so a removed edition simply disappears.
TRANSLATION_LANGS = [
    ("en", "English"), ("ta", "Tamil"), ("ur", "Urdu"), ("ml", "Malayalam"),
    ("hi", "Hindi"), ("id", "Indonesian"), ("bn", "Bengali"), ("tr", "Turkish"),
    ("fr", "French"), ("ms", "Malay"),
]
TRANSLATION_LANG_CODES = {c for c, _ in TRANSLATION_LANGS}
LANG_NAMES = dict(TRANSLATION_LANGS)


class ApiError(Exception):
    """A request failed; the message is safe to show to the user."""


def _friendly(exc):
    text = str(exc)
    if isinstance(exc, urllib.error.HTTPError):
        if exc.code == 429:
            return "The Quran service is busy. Try again in a minute."
        if exc.code == 404:
            return "Not available from the provider."
        return f"The Quran service returned an error ({exc.code})."
    if "timed out" in text or "timeout" in text.lower():
        return "The connection timed out. Check your internet and retry."
    if isinstance(exc, (urllib.error.URLError, OSError)):
        return "No internet connection, or the Quran service can't be reached."
    return "Something went wrong while loading. Retry in a moment."


# Cache ---------------------------------------------------------------------

class Cache:
    """JSON files in <data>/cache, capped by total size (oldest used go first)."""

    def __init__(self, folder, limit_mb=DEFAULT_CACHE_MB, enabled=True):
        self.folder = folder
        self.limit = int(limit_mb * 1024 * 1024)
        self.enabled = enabled
        self._lock = threading.Lock()
        os.makedirs(folder, exist_ok=True)

    def _path(self, key):
        return os.path.join(self.folder, hashlib.sha1(key.encode("utf-8")).hexdigest()[:24] + ".json")

    def get(self, key, max_age=None):
        if not self.enabled:
            return None
        path = self._path(key)
        try:
            st = os.stat(path)
            if max_age is not None and time.time() - st.st_mtime > max_age:
                return None
            with open(path, encoding="utf-8") as f:
                value = json.load(f)
            os.utime(path, None)                # mark as recently used
            return value
        except (OSError, ValueError):
            return None

    def put(self, key, value):
        if not self.enabled:
            return
        path = self._path(key)
        tmp = path + ".tmp"
        with self._lock:
            try:
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(value, f, ensure_ascii=False, separators=(",", ":"))
                os.replace(tmp, path)
            except OSError:
                return
            self._trim()

    def _entries(self):
        out = []
        try:
            for name in os.listdir(self.folder):
                p = os.path.join(self.folder, name)
                try:
                    st = os.stat(p)
                    out.append((st.st_mtime, st.st_size, p))
                except OSError:
                    pass
        except OSError:
            pass
        return out

    def _trim(self):
        entries = sorted(self._entries())
        total = sum(e[1] for e in entries)
        while entries and total > self.limit:
            _, size, p = entries.pop(0)
            try:
                os.remove(p)
                total -= size
            except OSError:
                pass

    def size(self):
        return sum(e[1] for e in self._entries())

    def clear(self):
        with self._lock:
            for _, _, p in self._entries():
                try:
                    os.remove(p)
                except OSError:
                    pass


# Text helpers ----------------------------------------------------------------

def strip_marks(s):
    """Arabic letters only: drops diacritics and Quranic annotation marks."""
    s = s.replace("﻿", "")
    return "".join(c for c in unicodedata.normalize("NFC", s)
                   if not unicodedata.category(c).startswith("M") and c not in "ـ")


def _skeleton(word):
    # Alef wasla and plain alef are the same letter for this comparison.
    return strip_marks(word).replace("ٱ", "ا")


def split_basmala(first_ayah, basmala):
    """AlQuran Cloud prefixes the Bismillah to verse 1 of surahs 2-114 (not 9).

    Returns (verse text without that prefix, True) when the first four words
    match the Bismillah letter for letter (ignoring diacritics, which differ in
    a few surahs such as 95 and 97); otherwise (text unchanged, False).
    Nothing inside the verse is changed.
    """
    words = first_ayah.split(" ")
    ref = basmala.replace("﻿", "").split(" ")
    if len(words) > 4 and len(ref) == 4 and all(_skeleton(a) == _skeleton(b) for a, b in zip(words, ref)):
        return " ".join(words[4:]), True
    return first_ayah, False


def normalise_latin(s):
    return re.sub(r"[^a-z0-9]", "", s.lower())


ARABIC_RE = re.compile(r"[؀-ۿ]")
REF_RE = re.compile(r"^\s*(\d{1,3})\s*(?:[:.\s]\s*(\d{1,3}))?\s*$")


def is_arabic(s):
    return bool(ARABIC_RE.search(s))


# Client ------------------------------------------------------------------------

class Client:
    def __init__(self, cache):
        self.cache = cache
        self._lock = threading.Lock()
        self._last = {}

    def get_json(self, url, cache_key=None, max_age=None, transform=None):
        """Fetch JSON (or the cached copy). transform(raw) -> what gets cached."""
        key = cache_key or url
        cached = self.cache.get(key, max_age)
        if cached is not None:
            return cached
        raw = self._fetch(url)
        value = transform(raw) if transform else raw
        self.cache.put(key, value)
        return value

    def _fetch(self, url):
        host = urllib.parse.urlsplit(url).netloc
        last_exc = None
        for attempt in range(2):
            with self._lock:
                wait = self._last.get(host, 0) + MIN_GAP - time.monotonic()
                if wait > 0:
                    time.sleep(wait)
                self._last[host] = time.monotonic()
            try:
                req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
                with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                    return json.loads(r.read().decode("utf-8"))
            except urllib.error.HTTPError as e:
                # The error carries the open response (its body is never read here);
                # close it, or the socket stays open until garbage collection.
                e.close()
                last_exc = e
                if e.code not in (429, 500, 502, 503, 504):
                    break
                time.sleep(1.5 * (attempt + 1))
            except Exception as e:  # network down, bad JSON
                last_exc = e
                time.sleep(0.8)
        raise ApiError(_friendly(last_exc))

    # Metadata ------------------------------------------------------------------

    def surahs(self):
        """[{n, ar, en, meaning, ayahs, place}] for all 114 surahs."""
        def tf(raw):
            out = []
            for s in raw["data"]:
                out.append({"n": s["number"], "ar": s["name"].replace("سُورَةُ ", "").strip(),
                            "en": s["englishName"], "meaning": s["englishNameTranslation"],
                            "ayahs": s["numberOfAyahs"], "place": s["revelationType"]})
            if len(out) != 114:
                raise ApiError("The surah list from the provider is incomplete.")
            return out
        return self.get_json(f"{AQ}/surah", "surahs:v1", 30 * 86400, tf)

    def translation_editions(self):
        """[{id, lang, name, native}] for the languages in TRANSLATION_LANGS, from both
        providers. QuranEnc ids start with "qe:" and also carry "version"."""
        def tf(raw):
            return [{"id": e["identifier"], "lang": e["language"], "name": e["englishName"],
                     "native": e["name"]}
                    for e in raw["data"] if e["language"] in TRANSLATION_LANG_CODES
                    and e.get("format") == "text"]
        # shortcut: if one provider fails, its list stays missing until the plugin restarts
        out, error = [], None
        for load in (lambda: self.get_json(f"{AQ}/edition?type=translation", "tr-editions:v1", 7 * 86400, tf),
                     self.qe_editions):
            try:
                out += load()
            except ApiError as e:
                error = e
        if not out and error:
            raise error
        return out

    def qe_editions(self):
        """QuranEnc's list, rechecked daily so a new version of a translation is noticed."""
        def tf(raw):
            return [{"id": "qe:" + t["key"], "lang": t["language_iso_code"], "native": "",
                     "name": t["title"].split(" - ", 1)[-1], "version": t["version"]}
                    for t in raw["translations"] if t["language_iso_code"] in TRANSLATION_LANG_CODES]
        try:
            return self.get_json(f"{QE}/translations/list", "qe-editions:v1", 86400, tf)
        except ApiError:
            old = self.cache.get("qe-editions:v1")     # offline: the last list still works
            if old is None:
                raise
            return old

    def reciters(self):
        """Every verse-by-verse reciter from both providers, as
        [{id, name, style, lang, provider, quality, kind}]."""
        out = []
        errors = []
        try:
            def tf_aq(raw):
                eds = []
                for e in raw["data"]:
                    if e.get("format") != "audio":
                        continue
                    ident = e["identifier"]
                    name = e["englishName"].strip()
                    style = "Mujawwad" if "mujawwad" in ident.lower() else None
                    if "(Mujawwad)" in name:
                        name = name.replace("(Mujawwad)", "").strip()
                    eds.append({"id": "aq:" + ident, "name": name, "style": style,
                                "lang": e["language"],
                                "alt": ident.endswith("-2"),
                                "kind": "recitation" if e["language"] == "ar" else "translation"})
                return eds
            out += self.get_json(f"{AQ}/edition?format=audio&type=versebyverse",
                                 "aq-reciters:v1", 7 * 86400, tf_aq)
        except ApiError as e:
            errors.append(str(e))
        try:
            def tf_qc(raw):
                return [{"id": f"qc:{r['id']}", "name": r["reciter_name"].replace("`", "'"),
                         "style": r.get("style"), "lang": "ar", "alt": False, "kind": "recitation"}
                        for r in raw["recitations"]]
            out += self.get_json(f"{QC}/resources/recitations", "qc-reciters:v1", 7 * 86400, tf_qc)
        except ApiError as e:
            errors.append(str(e))
        try:
            have = self.ea_list()["reciters"]
            out += [{"id": "ea:" + f, "name": n, "style": None, "lang": "ar", "alt": False,
                     "kind": "recitation", "bitrate": have[f]}
                    for f, n in EA_RECITERS.items() if f in have]
        except ApiError as e:
            errors.append(str(e))
        if not out:
            raise ApiError(errors[0] if errors else "No reciters available.")
        names = {"aq:": "AlQuran Cloud", "qc:": "Quran.com", "ea:": "EveryAyah"}
        for r in out:
            r["provider"] = names[r["id"][:3]]
        return out

    def ea_list(self):
        """EveryAyah's list: {"counts": [ayahs per surah], "reciters": {folder: bitrate}}."""
        def tf(raw):
            counts = raw["ayahCount"]
            if len(counts) != 114:
                raise ApiError("The reciter list from the provider is incomplete.")
            return {"counts": counts, "reciters": {r["subfolder"]: r.get("bitrate", "")
                                                   for k, r in raw.items() if k != "ayahCount"}}
        return self.get_json(f"{EA}/recitations.js", "ea-list:v1", 7 * 86400, tf)

    # Text ------------------------------------------------------------------------

    def basmala(self):
        """The Bismillah exactly as verse 1:1 of the Uthmani text."""
        return self.surah_text(1)["ayahs"][0]

    def surah_text(self, n):
        """{"ayahs": [text...], "basmala": bool, "sajda": [ayah numbers], "source": str}."""
        def tf(raw):
            ayahs = raw["data"]["ayahs"]
            texts = [a["text"].replace("﻿", "") for a in ayahs]
            sajda = [a["numberInSurah"] for a in ayahs if a.get("sajda")]
            return {"ayahs": texts, "sajda": sajda, "source": "Tanzil Uthmani via AlQuran Cloud"}
        try:
            data = self.get_json(f"{AQ}/surah/{n}/{TEXT_EDITION}", f"text:{n}:v1", None, tf)
        except ApiError:
            data = self._surah_text_qc(n)
        data = dict(data)
        data["basmala"] = False
        if n not in (1, 9) and data.get("prefixed", True) and data["source"].startswith("Tanzil"):
            ref = self.basmala() if n != 1 else None
            if ref:
                rest, found = split_basmala(data["ayahs"][0], ref)
                if found:
                    data["ayahs"] = [rest] + data["ayahs"][1:]
                    data["basmala"] = True
        elif n not in (1, 9):
            data["basmala"] = True       # Quran.com never prefixes it
        return data

    def _surah_text_qc(self, n):
        def tf(raw):
            return {"ayahs": [v["text_uthmani"].strip() for v in raw["verses"]], "sajda": [],
                    "source": "Uthmani text via Quran.com", "prefixed": False}
        return self.get_json(f"{QC}/quran/verses/uthmani?chapter_number={n}", f"text-qc:{n}:v1", None, tf)

    def translation(self, n, edition):
        """[text per ayah]. For QuranEnc: {"version", "ayahs"}, where an ayah with
        footnotes is [text, footnotes], both exactly as published."""
        if edition.startswith("qe:"):
            return self._qe_translation(n, edition)

        def tf(raw):
            return [a["text"].replace("﻿", "").strip() for a in raw["data"]["ayahs"]]
        return self.get_json(f"{AQ}/surah/{n}/{urllib.parse.quote(edition)}", f"tr:{edition}:{n}:v1", None, tf)

    def _qe_translation(self, n, edition):
        version = next((e["version"] for e in self.qe_editions() if e["id"] == edition), None)
        if version is None:
            raise ApiError("Not available from the provider.")

        def tf(raw):
            rows = sorted(raw["result"], key=lambda r: int(r["aya"]))
            return {"version": version, "ayahs": [[r["translation"], r["footnotes"]] if r.get("footnotes")
                                                  else r["translation"] for r in rows]}
        key = urllib.parse.quote(edition[3:])
        # The version is in the cache key, so a new release is fetched again.
        return self.get_json(f"{QE}/translation/sura/{key}/{n}", f"tr:{edition}:{n}:{version}", None, tf)

    # Audio -------------------------------------------------------------------------

    def audio_urls(self, reciter_id, n):
        """[[url, fallback...] per ayah] for one surah, from the provider's metadata."""
        if reciter_id.startswith("aq:"):
            ed = reciter_id[3:]

            def tf(raw):
                out = []
                for a in raw["data"]["ayahs"]:
                    urls = [a.get("audio")] + list(a.get("audioSecondary") or [])
                    out.append([u for u in urls if u])
                return out
            return self.get_json(f"{AQ}/surah/{n}/{urllib.parse.quote(ed)}", f"au:{ed}:{n}:v1", 3 * 86400, tf)
        if reciter_id.startswith("qc:"):
            rid = reciter_id[3:]

            def tf(raw):
                files = sorted(raw["audio_files"], key=lambda f: int(f["verse_key"].split(":")[1]))
                return [[_qc_url(f["url"])] for f in files]
            return self.get_json(f"{QC}/recitations/{rid}/by_chapter/{n}?per_page=300",
                                 f"au-qc:{rid}:{n}:v1", 3 * 86400, tf)
        if reciter_id.startswith("ea:"):
            folder = reciter_id[3:]
            data = self.ea_list()
            if folder not in data["reciters"]:
                raise ApiError("Not available from the provider.")
            return [[f"{EA}/{urllib.parse.quote(folder)}/{n:03d}{a:03d}.mp3"]
                    for a in range(1, data["counts"][n - 1] + 1)]
        raise ApiError("Unknown reciter.")

    # Search --------------------------------------------------------------------------

    def search_text(self, query, edition=None):
        """[{s, a, text, edition}] from the provider's search (max 50 shown)."""
        q = query.strip()
        if is_arabic(q):
            q = strip_marks(q)
            edition = SEARCH_AR_EDITION
        edition = edition or "en.sahih"
        url = f"{AQ}/search/{urllib.parse.quote(q)}/all/{urllib.parse.quote(edition)}"

        def tf(raw):
            data = raw.get("data") or {}
            matches = data.get("matches") or [] if isinstance(data, dict) else []
            return {"count": data.get("count", len(matches)) if isinstance(data, dict) else 0,
                    "matches": [{"s": m["surah"]["number"], "a": m["numberInSurah"],
                                 "text": m["text"].replace("﻿", "")} for m in matches[:50]]}
        try:
            res = self.get_json(url, f"search:{edition}:{q.lower()}:v1", 86400, tf)
        except ApiError as e:
            if "Not available" in str(e):          # the API answers 404 for "no matches"
                return {"count": 0, "matches": [], "edition": edition}
            raise
        res = dict(res)
        res["edition"] = edition
        return res


def _qc_url(u):
    if u.startswith("//"):
        return "https:" + u
    if u.startswith("http"):
        return u
    return QC_AUDIO + u.lstrip("/")


def find_surahs(surahs, query):
    """Local search over surah names: number, English, meaning or Arabic."""
    q = query.strip()
    if not q or not surahs:
        return []
    if is_arabic(q):
        sq = _skeleton(q)
        return [s for s in surahs if sq in _skeleton(s["ar"])]
    nq = normalise_latin(q)
    if not nq:
        return []
    out = []
    for s in surahs:
        hay = normalise_latin(s["en"]) + "|" + normalise_latin(s["meaning"])
        loose = hay.replace("aa", "a").replace("ee", "i").replace("oo", "u")
        if nq in hay or nq.replace("aa", "a") in loose or nq == str(s["n"]):
            out.append(s)
    return out


def parse_ref(query, surahs=None):
    """"2:255", "2 255", "36" -> (surah, ayah or None), validated; else None."""
    m = REF_RE.match(query or "")
    if not m:
        return None
    s = int(m.group(1))
    a = int(m.group(2)) if m.group(2) else None
    if not 1 <= s <= 114:
        return None
    if surahs and a is not None:
        if not 1 <= a <= surahs[s - 1]["ayahs"]:
            return None
    return s, a
