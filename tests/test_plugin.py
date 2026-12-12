"""Tests for the Quran plugin. Run with the Python that ships with Fenn:

    & "$env:LOCALAPPDATA\\fenn\\runtimes\\python\\python.exe" -m unittest discover -s tests -v

Offline by default. Set QURAN_ONLINE=1 to also check the live providers:
all 114 surahs (6236 ayahs), the six main translation languages, and that
every reciter's audio exists for a sample of surahs.
"""

import json
import os
import py_compile
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import time
import tomllib
import unittest
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import api      # noqa: E402
import fenn     # noqa: E402
import store    # noqa: E402
import views    # noqa: E402
import main     # noqa: E402

ONLINE = os.environ.get("QURAN_ONLINE") == "1"
ARABIC = re.compile(r"[؀-ۿ]")
LATIN_OR_DIGIT = re.compile(r"[A-Za-z0-9]")
ALLOWED_KEYS = {"id", "name", "icon", "size", "run", "mode", "page_size", "hotkey", "description",
                "author", "version", "accepts_files", "interval", "taskbar"}

# A tiny fake Quran so the offline tests never touch the network. The strings
# are placeholders, not Quran text.
FAKE_SURAHS = [{"n": n, "ar": "سورة", "en": f"Surah{n}", "meaning": "M", "ayahs": 7 if n != 2 else 25,
                "place": "Meccan"} for n in range(1, 115)]


class FakeApp:
    def __init__(self, folder):
        self.data_dir = folder
        self.page_open = True
        self._inbox = queue.Queue()
        self.opened = []

    def load(self, name, default=None):
        try:
            with open(os.path.join(self.data_dir, name + ".json"), encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return default

    def save(self, name, value):
        with open(os.path.join(self.data_dir, name + ".json"), "w", encoding="utf-8") as f:
            json.dump(value, f)

    def open(self, target):
        self.opened.append(target)


class FakeEngine:
    def __init__(self):
        self.calls = []
        self.volume = 0.8
        self.speed = 1.0

    def play(self, token, urls, next_urls=None, start_ms=0):
        self.calls.append(("play", token, urls[0] if urls else None))

    def pause(self):
        self.calls.append(("pause",))

    def resume(self):
        self.calls.append(("resume",))

    def stop(self):
        self.calls.append(("stop",))

    def set_volume(self, v):
        self.volume = v

    def set_speed(self, s):
        self.speed = s

    def shutdown(self):
        pass


def make_controller(tmp):
    app = FakeApp(tmp)
    c = main.Controller(app)
    c.engine = FakeEngine()
    c.surahs = FAKE_SURAHS
    c.reciters = [{"id": "aq:ar.test", "name": "Test", "style": None, "lang": "ar", "alt": False,
                   "kind": "recitation", "provider": "AlQuran Cloud"}]
    c.tr_editions = [{"id": "en.sahih", "lang": "en", "name": "Saheeh International", "native": ""}]
    c.store.settings["reciter"] = "aq:ar.test"
    c.player["reciter"] = "aq:ar.test"
    for s in (1, 2, 3, 114):
        n = FAKE_SURAHS[s - 1]["ayahs"]
        c.text[s] = {"ayahs": ["نص"] * n, "basmala": s not in (1, 9), "sajda": [], "source": "Test"}
        c.trans[("en.sahih", s)] = [f"t{i}" for i in range(1, n + 1)]
        c.urls[("aq:ar.test", s)] = [[f"https://x/{s}/{i}.mp3"] for i in range(1, n + 1)]
    c.basmala_text = "بسم"
    c._trim_memory = lambda: None          # keep the fixtures above
    c.ensure_text = lambda s: None
    c.sent = {}
    c._send = lambda surface, message: None   # keep test output quiet
    return c


# View checks ---------------------------------------------------------------------

def walk(node, parent=None, problems=None, path="root"):
    problems = [] if problems is None else problems
    t = node.get("type")
    if node.get("justify") not in (None, "start", "center", "end"):
        problems.append(f"{path}: justify={node['justify']}")
    if t == "text":
        txt = node["text"]
        if ARABIC.search(txt) and LATIN_OR_DIGIT.search(txt):
            problems.append(f"{path}: Arabic mixed with Latin/digits: {txt[:40]!r}")
        if node.get("wrap") and parent is not None and parent.get("type") == "row" and parent.get("align") == "center" \
                and False:
            pass
    if t == "input" and not node.get("width"):
        problems.append(f"{path}: text input without width")
    if t == "row" and parent is not None and parent.get("type") in ("column", "card"):
        if not any(ch.get("type") == "spacer" for ch in node["children"]):
            problems.append(f"{path}: row in a column without a spacer")
    if t == "list":
        for it in node["items"]:
            for k in ("title", "subtitle"):
                v = it.get(k) or ""
                if ARABIC.search(v) and LATIN_OR_DIGIT.search(v) and k == "title":
                    problems.append(f"{path}: list title mixes Arabic and Latin: {v[:40]!r}")
    for i, ch in enumerate(node.get("children", [])):
        walk(ch, node, problems, f"{path}/{t}[{i}]")
    return problems


class QuranEnc(unittest.TestCase):
    LIST = {"translations": [{"key": "english_x", "language_iso_code": "en", "version": "1.2.3",
                              "title": "English Translation - Some Center"}]}
    SURA = {"result": [{"aya": "2", "translation": "two", "footnotes": ""},
                       {"aya": "1", "translation": "one[1]", "footnotes": "[1] foot"}]}

    def test_text_footnotes_version_and_credit(self):
        with tempfile.TemporaryDirectory() as tmp:
            client = api.Client(api.Cache(tmp))
            client._fetch = lambda url: self.LIST if "list" in url else self.SURA
            data = client.translation(2, "qe:english_x")
            self.assertEqual(data, {"version": "1.2.3", "ayahs": [["one[1]", "[1] foot"], "two"]})
            c = make_controller(tmp)
            c.tr_editions = c.tr_editions + client.qe_editions()
            c.store.settings["translations"] = ["qe:english_x"]
            c.draw = lambda *a: None
            c.on_bg({"key": "tr:qe:english_x:2", "data": data})
            credit = "Source: QuranEnc.com · Some Center · version 1.2.3"
            self.assertEqual(c.quranenc_credits(2), [credit])
            self.assertIn(credit, c.attribution(2))
            c.reader.update(s=2, start=1)
            for view in (views.reader(c), views.translations(c)):
                self.assertEqual(walk(view), [])
            shown = str(views.reader(c))
            self.assertIn(credit, shown)
            self.assertIn("[1] foot", shown)
            self.assertEqual(c.search_edition(), "en.sahih")

    def test_english_quoting_arabic_stays_left_to_right(self):
        node, = views.translation_nodes("The word نص means text here", "dim")
        self.assertTrue(node.get("wrap"))

    def test_failed_list_keeps_the_choice(self):
        with tempfile.TemporaryDirectory() as tmp:
            c = make_controller(tmp)
            c.draw = lambda *a: None
            c.store.settings["translations"] = ["en.sahih", "qe:english_x"]
            c.on_bg({"key": "tr-editions", "data": list(c.tr_editions)})
            self.assertEqual(c.store.settings["translations"], ["en.sahih", "qe:english_x"])


class EveryAyah(unittest.TestCase):
    LIST = {"ayahCount": [7, 286] + [3] * 112,
            "67": {"subfolder": "Yasser_Ad-Dussary_128kbps", "name": "x", "bitrate": "128kbps"}}

    def client(self, tmp):
        client = api.Client(api.Cache(tmp))
        client._fetch = lambda url: self.LIST if url.endswith("recitations.js") else {"data": [{"identifier": "ar.x", "language": "ar", "englishName": "X", "format": "audio"}], "recitations": []}
        return client

    def test_reciter_and_one_file_per_ayah(self):
        with tempfile.TemporaryDirectory() as tmp:
            client = self.client(tmp)
            r, = [r for r in client.reciters() if r["id"].startswith("ea:")]
            self.assertEqual((r["name"], r["provider"], r["bitrate"]), ("Yasser ad-Dussary", "EveryAyah", "128kbps"))
            urls = client.audio_urls(r["id"], 2)
            self.assertEqual(len(urls), 286)
            self.assertEqual(urls[254], ["https://everyayah.com/data/Yasser_Ad-Dussary_128kbps/002255.mp3"])
            with self.assertRaises(api.ApiError):
                client.audio_urls("ea:Gone_128kbps", 1)

    def test_dropped_from_their_list_means_not_offered(self):
        with tempfile.TemporaryDirectory() as tmp:
            client = self.client(tmp)
            self.LIST = {"ayahCount": [7] * 114}
            self.assertEqual([r for r in client.reciters() if r["id"].startswith("ea:")], [])

    def test_choice_is_kept(self):
        self.assertEqual(store.clean_settings({"reciter": "ea:Yasser_Ad-Dussary_128kbps"})["reciter"],
                         "ea:Yasser_Ad-Dussary_128kbps")


class Manifest(unittest.TestCase):
    def test_manifest(self):
        with open(os.path.join(ROOT, "plugin.toml"), "rb") as f:
            m = tomllib.load(f)
        self.assertEqual(m["id"], "quran")
        self.assertEqual(m["run"], ["python", "main.py"])
        self.assertTrue(set(m) <= ALLOWED_KEYS, set(m) - ALLOWED_KEYS)

    def test_compiles(self):
        for name in os.listdir(ROOT):
            if name.endswith(".py"):
                py_compile.compile(os.path.join(ROOT, name), doraise=True)

    def test_package_is_small(self):
        total = 0
        for dirpath, dirs, files in os.walk(ROOT):
            dirs[:] = [d for d in dirs if d not in ("__pycache__", ".data", "tests", "docs", ".git")]
            total += sum(os.path.getsize(os.path.join(dirpath, f)) for f in files)
        self.assertLess(total, 1 * 1024 * 1024, f"plugin files are {total} bytes")


class Text(unittest.TestCase):
    BASMALA = "﻿بِسْمِ ٱللَّهِ ٱلرَّحْمَٰنِ ٱلرَّحِيمِ"

    def test_split_basmala(self):
        rest, found = api.split_basmala("بِسْمِ ٱللَّهِ ٱلرَّحْمَٰنِ ٱلرَّحِيمِ الٓمٓ", self.BASMALA)
        self.assertTrue(found)
        self.assertEqual(rest, "الٓمٓ")

    def test_split_basmala_variant_diacritics(self):
        rest, found = api.split_basmala("بِّسْمِ ٱللَّهِ ٱلرَّحْمَٰنِ ٱلرَّحِيمِ وَٱلتِّينِ", self.BASMALA)
        self.assertTrue(found)
        self.assertEqual(rest, "وَٱلتِّينِ")

    def test_no_basmala_left_alone(self):
        s = "بَرَآءَةٌۭ مِّنَ ٱللَّهِ وَرَسُولِهِۦٓ إِلَى"
        self.assertEqual(api.split_basmala(s, self.BASMALA), (s, False))

    def test_parse_ref(self):
        self.assertEqual(api.parse_ref("2:255", FAKE_SURAHS), None)      # fake 2 has 25 ayahs
        self.assertEqual(api.parse_ref("2:25", FAKE_SURAHS), (2, 25))
        self.assertEqual(api.parse_ref("36"), (36, None))
        self.assertEqual(api.parse_ref("115"), None)
        self.assertEqual(api.parse_ref("mercy"), None)

    def test_find_surahs(self):
        real = [{"n": 36, "en": "Yaseen", "meaning": "Yaseen", "ar": "يس", "ayahs": 83, "place": "Meccan"},
                {"n": 1, "en": "Al-Faatiha", "meaning": "The Opening", "ar": "الفاتحة", "ayahs": 7, "place": "Meccan"}]
        self.assertEqual([s["n"] for s in api.find_surahs(real, "fatiha")], [1])
        self.assertEqual([s["n"] for s in api.find_surahs(real, "opening")], [1])
        self.assertEqual([s["n"] for s in api.find_surahs(real, "يس")], [36])


def check_rtl_lines(test, text):
    for size in views.PX_PER_LETTER:
        lines = views.rtl_lines(text, size)
        test.assertEqual(" ".join(lines), text, size)            # nothing added, lost or moved
        for ln in lines:
            first = ln.split(" ")[0]
            test.assertTrue(views._letters(first) > 0 or ln == lines[0], (size, ln))
            words = ln.split(" ")
            est = sum(views._letters(w) + 1 for w in words) * views.PX_PER_LETTER[size]
            test.assertTrue(est <= views.LINE_BUDGET + views.PX_PER_LETTER[size] or len(words) == 1, (size, ln))


class RightToLeft(unittest.TestCase):
    def test_lines_keep_text_and_order(self):
        # Placeholder Arabic-script words (not Quran text), with a pause mark word.
        text = " ".join(["كلمة", "طويلةجدا", "ۚ", "قصيرة"] * 40)
        check_rtl_lines(self, text)
        self.assertGreater(len(views.rtl_lines(text, "huge")), len(views.rtl_lines(text, "title")))

    def test_screens_never_wrap_arabic(self):
        tmp = tempfile.mkdtemp()
        try:
            c = make_controller(tmp)
            c.font.use("system")             # the Segoe UI fallback breaks lines itself
            views.configure(c.font, True, None)
            c.text[2]["ayahs"][0] = " ".join(["كلمة"] * 120)
            c.reader = {"s": 2, "start": 1}
            for size in range(4):
                c.store.settings["arabic_size"] = size
                found = []

                def scan(n):
                    if n.get("type") == "text" and ARABIC.search(n["text"]):
                        found.append(n)
                    for ch in n.get("children", []):
                        scan(ch)
                scan(views.reader(c))
                self.assertTrue(found)
                self.assertTrue(all(n.get("wrap") is False for n in found if len(n["text"]) > 30))
        finally:
            shutil.rmtree(tmp)


class Fonts(unittest.TestCase):
    """Arabic drawn with a real Arabic font as a PNG (placeholder words, not Quran text)."""

    def setUp(self):
        import arabic_font
        self.af = arabic_font
        if not arabic_font.available():
            self.skipTest("no Arabic font from the list is installed")

    def png_size(self, b64):
        import base64 as b
        data = b.b64decode(b64)
        self.assertEqual(data[:8], bytes([137]) + b"PNG" + bytes([13, 10, 26, 10]))
        return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")

    def test_draws_and_wraps(self):
        r = self.af.Renderer()
        self.assertTrue(r.use("auto"))
        short = r.image("كلمة", "title", "#FFFFFF", width=470)
        long = r.image(" ".join(["كلمة"] * 60), "title", "#FFFFFF", width=470)
        self.assertEqual(short["w"], 470)
        self.assertGreater(long["h"], short["h"] * 2)          # wrapped onto several lines
        w, h = self.png_size(long["b64"])
        self.assertEqual((w, h), (470 * self.af.SCALE, long["h"] * self.af.SCALE))
        self.assertIs(r.image("كلمة", "title", "#FFFFFF", width=470), short)   # cached

    def test_reader_uses_images_and_font_setting_persists(self):
        tmp = tempfile.mkdtemp()
        try:
            c = make_controller(tmp)
            c.reader = {"s": 2, "start": 1}
            c.store.settings["arabic_font"] = "auto"
            c.font.use("auto")
            views.configure(c.font, True, "#3D8BFF")
            found = []

            def scan(n):
                if n.get("type") == "image":
                    found.append(n)
                for ch in n.get("children", []):
                    scan(ch)
            scan(views.reader(c))
            self.assertTrue(found)
            last = len(c.font_choices()) - 1                   # Segoe UI is always the last chip
            c.on_event({"id": "set:arabic_font", "kind": "change", "value": {"index": last}})
            self.assertEqual(c.store.settings["arabic_font"], "system")
            self.assertIsNone(c.font.face)
            found.clear()
            scan(views.reader(c))
            self.assertFalse(found)
        finally:
            views.configure(None, True, None)
            shutil.rmtree(tmp)


class HomeSearch(unittest.TestCase):
    def test_reference_and_text_search(self):
        tmp = tempfile.mkdtemp()
        try:
            c = make_controller(tmp)
            c.run_search = lambda: None
            c.on_event({"id": "hq", "kind": "change", "value": "2:5"})
            self.assertEqual(walk(views.home(c)), [])
            c.on_event({"id": "hq", "kind": "submit", "value": "2:5"})
            self.assertEqual((c.view, c.reader["s"], c.reader["start"]), ("read", 2, 5))
            c.view = "home"
            c.on_event({"id": "hq", "kind": "change", "value": "mercy"})
            c.on_event({"id": "hq:search", "kind": "click"})
            self.assertEqual((c.view, c.search_state["q"]), ("search", "mercy"))
            c.on_event({"id": "hq:clear", "kind": "click"})
            self.assertEqual(c.home_query, "")
        finally:
            shutil.rmtree(tmp)


class Credit(unittest.TestCase):
    def test_author_and_review_request_are_shown(self):
        tmp = tempfile.mkdtemp()
        try:
            c = make_controller(tmp)
            for view in (views.home(c), views.settings(c)):
                raw = json.dumps(view, ensure_ascii=False)
                self.assertIn("Made by Dhaanis Ali", raw)
                self.assertIn("review in Fenn's Plugins tab", raw)
            with open(os.path.join(ROOT, "plugin.toml"), "rb") as f:
                self.assertEqual(tomllib.load(f)["author"], "Dhaanis Ali")
        finally:
            shutil.rmtree(tmp)


class Network(unittest.TestCase):
    def test_http_error_response_is_closed(self):
        """An HTTP error (e.g. the 404 AlQuran Cloud sends for "no matches") must
        not leave its connection open."""
        import io
        import urllib.error
        body = io.BytesIO(b"{}")
        err = urllib.error.HTTPError("https://x/", 404, "Not Found", {}, body)
        real = urllib.request.urlopen
        urllib.request.urlopen = lambda *a, **k: (_ for _ in ()).throw(err)
        try:
            tmp = tempfile.mkdtemp()
            client = api.Client(api.Cache(tmp, enabled=False))
            with self.assertRaises(api.ApiError):
                client._fetch("https://x/")
            self.assertTrue(body.closed)
        finally:
            urllib.request.urlopen = real
            shutil.rmtree(tmp, ignore_errors=True)


class Cache(unittest.TestCase):
    def test_limit_and_clear(self):
        tmp = tempfile.mkdtemp()
        try:
            c = api.Cache(tmp, limit_mb=0.05)
            for i in range(30):
                c.put(f"k{i}", "x" * 5000)
                time.sleep(0.01)
            self.assertLessEqual(c.size(), 0.05 * 1024 * 1024)
            self.assertIsNone(c.get("k0"))
            self.assertIsNotNone(c.get("k29"))
            c.clear()
            self.assertEqual(c.size(), 0)
            c.enabled = False
            c.put("a", 1)
            self.assertIsNone(c.get("a"))
        finally:
            shutil.rmtree(tmp)


class Storage(unittest.TestCase):
    def test_bad_files_fall_back(self):
        self.assertEqual(store.clean_settings("junk"), store.DEFAULT_SETTINGS)
        s = store.clean_settings({"arabic_size": 99, "volume": 5, "reciter": "evil", "translations": [1, "en.x"]})
        self.assertEqual(s["arabic_size"], store.DEFAULT_SETTINGS["arabic_size"])
        self.assertEqual(s["volume"], 0.8)
        self.assertEqual(s["reciter"], store.DEFAULT_SETTINGS["reciter"])
        self.assertEqual(s["translations"], ["en.x"])
        lib = store.clean_library({"bookmarks": {"2:255": {"note": "x"}, "bad": 1, "999:1": {}},
                                   "fav_surahs": [1, 1, 200], "last_read": [2, 5]})
        self.assertEqual(list(lib["bookmarks"]), ["2:255"])
        self.assertEqual(lib["fav_surahs"], [1])
        self.assertEqual(lib["last_read"], [2, 5])

    def test_persistence_round_trip(self):
        tmp = tempfile.mkdtemp()
        try:
            app = FakeApp(tmp)
            st = store.Store(app)
            st.toggle_bookmark(2, 255)
            st.set_note(2, 255, "Ayat al-Kursi")
            st.toggle_fav_surah(36)
            st.toggle_fav_reciter("qc:7")
            st.mark_read(18, 10)
            st.mark_played(36, 1, "qc:7")
            st.settings["arabic_size"] = 3
            st.save_settings()
            again = store.Store(FakeApp(tmp))
            self.assertEqual(again.note(2, 255), "Ayat al-Kursi")
            self.assertEqual(again.library["fav_surahs"], [36])
            self.assertEqual(again.settings["fav_reciters"], ["qc:7"])
            self.assertEqual(again.library["last_read"], [18, 10])
            self.assertEqual(again.library["session"]["s"], 36)
            self.assertEqual(again.library["recent_played"][0]["reciter"], "qc:7")
            self.assertEqual(again.settings["arabic_size"], 3)
        finally:
            shutil.rmtree(tmp)


class Screens(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.c = make_controller(self.tmp)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def all_views(self):
        c = self.c
        out = {}
        c.listen_more = True                 # walk the full listening screen too
        for name in ("home", "read", "listen", "search", "bookmarks", "reciters", "translations",
                     "settings", "note"):
            c.view = name
            builder = {"home": views.home, "read": views.reader, "listen": views.listen,
                       "search": views.search, "bookmarks": views.bookmarks, "reciters": views.reciters,
                       "translations": views.translations, "settings": views.settings,
                       "note": views.note_editor}[name]
            out[name] = builder(c)
        out["history"] = views.history(c, time.time())
        out["tile"] = views.tile(c)
        import taskbar
        out["bar_preview"] = taskbar.preview(c)
        out["bar_popup"] = taskbar.popup(c)[0]
        for size, w, h in (("small", 130, 60), ("square", 104, 104), ("wide", 280, 60), ("large", 300, 150)):
            c.app.tile_size, c.app.tile_width, c.app.tile_height = size, w, h
            out[f"tile_{size}"] = views.tile(c)
        c.app.tile_size = c.app.tile_width = c.app.tile_height = None
        return out

    def check(self):
        for name, view in self.all_views().items():
            problems = walk(view)
            self.assertEqual(problems, [], f"{name}: {problems}")
            json.dumps(view, ensure_ascii=False)

    def test_idle(self):
        self.check()

    def test_home_ids_are_unique(self):
        # Fenn ignores clicks on a list row whose id is repeated (a favourite is also in "All surahs")
        c = self.c
        c.store.toggle_fav_surah(1)                      # 1 is also in Quick open
        ids = []

        def collect(node):
            if isinstance(node, dict):
                ids.extend([node["id"]] if "id" in node else [])
                node = list(node.values())
            if isinstance(node, list):
                for child in node:
                    collect(child)

        collect(views.home(c))
        self.assertEqual(sorted(i for i in set(ids) if ids.count(i) > 1), [])
        c.on_event({"id": "fs:1", "kind": "click"})
        self.assertEqual((c.view, c.reader["s"]), ("read", 1))

    def test_playing_with_everything_on(self):
        c = self.c
        c.store.toggle_bookmark(2, 3)
        c.store.set_note(2, 3, "note")
        c.store.toggle_fav_surah(2)
        c.store.mark_read(2, 1)
        c.reader = {"s": 2, "start": 1}
        c.play(2, 3)
        c.on_audio({"type": "audio", "ev": "playing", "token": c.player["token"], "pos": 0, "len": 5000})
        c.player.update(range=[2, 4], range_on=True)
        c.sleep_index = 2
        c.sleep_at = time.monotonic() + 600
        c.search_state.update(q="mercy", status="done", results={"count": 1, "edition": "en.sahih",
                                                                  "matches": [{"s": 2, "a": 3, "text": "x"}]})
        c.note_target = (2, 3)
        self.check()

    def test_errors_and_loading(self):
        c = self.c
        c.errors.update({"surahs": "x", "reciters": "x", "tr-editions": "x", "text:5": "x"})
        c.reader = {"s": 5, "start": 1}
        self.check()
        c.errors.clear()
        c.surahs = c.reciters = c.tr_editions = None
        self.check()

    def test_arabic_search_snippets(self):
        c = self.c
        c.search_state.update(q="رحمن", status="done", results={"count": 1, "edition": api.SEARCH_AR_EDITION,
                                                                 "matches": [{"s": 1, "a": 3, "text": "الرحمن الرحيم"}]})
        c.view = "search"
        self.assertEqual(walk(views.search(c)), [])

    def test_ring_button(self):
        c = self.c
        c.play(2, 3)
        c.on_audio({"type": "audio", "ev": "playing", "token": c.player["token"], "pos": 2500, "len": 5000})
        ring = views.ring_button(c)
        self.assertEqual(ring["id"], "plring:toggle")
        arcs = [s for s in ring["shapes"] if s["type"] == "arc"]
        self.assertEqual(arcs[0]["end"], 180)                          # half the ayah played
        c.on_event({"type": "event", "id": "plring:toggle", "kind": "key", "value": {}})
        self.assertNotIn(("pause",), c.engine.calls)                    # only clicks count
        c.on_event({"type": "event", "id": "plring:toggle", "kind": "click", "value": {"x": 1, "y": 1}})
        self.assertIn(("pause",), c.engine.calls)
        import taskbar
        view, _ = taskbar.popup(c)
        self.assertIn("pl:toggle", json.dumps(view))
        self.assertEqual(walk(view), [])


class Playback(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.c = make_controller(self.tmp)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def end(self):
        c = self.c
        c.on_audio({"type": "audio", "ev": "playing", "token": c.player["token"], "pos": 0, "len": 1000})
        c.on_audio({"type": "audio", "ev": "ended", "token": c.player["token"]})

    def last_url(self):
        return [x for x in self.c.engine.calls if x[0] == "play"][-1][2]

    def test_basmala_then_ayahs(self):
        c = self.c
        c.play(2, 1)
        self.assertTrue(c.player["basmala"])
        self.assertEqual(self.last_url(), "https://x/1/1.mp3")      # Al-Fatiha 1:1 is the Bismillah
        self.end()
        self.assertEqual(self.last_url(), "https://x/2/1.mp3")
        self.end()
        self.assertEqual((c.player["s"], c.player["a"]), (2, 2))

    def test_no_basmala_for_fatiha_and_tawbah(self):
        c = self.c
        c.play(1, 1)
        self.assertFalse(c.player["basmala"])

    def test_auto_next_surah(self):
        c = self.c
        c.play(3, 7, allow_basmala=False)
        self.end()
        self.assertEqual((c.player["s"], c.player["a"], c.player["basmala"]), (4, 1, True))

    def test_stop_at_end_without_auto_next(self):
        c = self.c
        c.store.settings["auto_next_surah"] = False
        c.play(3, 7, allow_basmala=False)
        self.end()
        self.assertEqual(c.player["state"], "idle")

    def test_end_of_quran(self):
        c = self.c
        c.play(114, 7, allow_basmala=False)
        self.end()
        self.assertEqual(c.player["state"], "idle")

    def test_repeat_ayah(self):
        c = self.c
        c.store.settings["repeat"] = 2                  # 3 plays in total
        c.play(2, 5, allow_basmala=False)
        for _ in range(3):
            self.assertEqual(c.player["a"], 5)
            self.end()
        self.assertEqual(c.player["a"], 6)

    def test_range_loop(self):
        c = self.c
        c.play(2, 3, allow_basmala=False)
        c.on_range("from", "submit", "3")
        c.on_range("to", "submit", "4")
        c.on_range("on", "change", True)
        seen = []
        for _ in range(5):
            seen.append(c.player["a"])
            self.end()
        self.assertEqual(seen, [3, 4, 3, 4, 3])

    def test_not_continuous(self):
        c = self.c
        c.store.settings["continuous"] = False
        c.play(2, 5, allow_basmala=False)
        self.end()
        self.assertEqual(c.player["state"], "idle")
        self.assertEqual(c.player["a"], 5)

    def test_sleep_at_surah_end(self):
        c = self.c
        c.sleep_index = len(store.SLEEP_MIN) - 1
        c.play(3, 7, allow_basmala=False)
        self.end()
        self.assertEqual(c.player["state"], "idle")
        self.assertEqual(c.player["s"], 3)

    def test_sleep_timer(self):
        c = self.c
        c.play(2, 2, allow_basmala=False)
        c.on_audio({"type": "audio", "ev": "playing", "token": c.player["token"], "pos": 0, "len": 1000})
        c.sleep_at = time.monotonic() - 1
        c.tick()
        self.assertIn(("pause",), c.engine.calls)

    def test_stale_events_ignored(self):
        c = self.c
        c.play(2, 2, allow_basmala=False)
        old = c.player["token"]
        c.play(2, 9, allow_basmala=False)
        c.on_audio({"type": "audio", "ev": "ended", "token": old})
        self.assertEqual(c.player["a"], 9)

    def test_error_and_retry_from_position(self):
        c = self.c
        c.play(2, 2, allow_basmala=False)
        c.on_audio({"type": "audio", "ev": "error", "token": c.player["token"], "msg": "x", "pos": 1200})
        self.assertEqual(c.player["state"], "error")
        c.on_event({"id": "pl:retry", "kind": "click"})
        self.assertEqual(c.player["state"], "loading")
        self.assertEqual(self.last_url(), "https://x/2/2.mp3")

    def test_prev_next_cross_surah(self):
        c = self.c
        c.play(3, 1, allow_basmala=False)
        c.on_event({"id": "pl:prev", "kind": "click"})
        self.assertEqual((c.player["s"], c.player["a"]), (2, 25))
        c.on_event({"id": "pl:next", "kind": "click"})
        self.assertEqual((c.player["s"], c.player["a"]), (3, 1))

    def test_follow_moves_reading_page(self):
        c = self.c
        c.view = "read"
        c.reader = {"s": 2, "start": 1}
        c.play(2, 10, allow_basmala=False)
        self.assertEqual(c.reader["start"], 10)        # the recited ayah is at the top, not off screen
        self.end()
        self.assertEqual(c.reader["start"], 11)

    def test_follow_leaves_you_where_you_browsed(self):
        c = self.c
        c.view = "read"
        c.reader = {"s": 2, "start": 1}
        c.play(2, 4, allow_basmala=False)
        gen0 = c.jump_gen
        c.on_event({"id": "jump", "kind": "submit", "value": "20"})      # read ahead
        self.end()
        self.assertEqual((c.player["a"], c.reader["start"]), (5, 20))
        self.assertIn(f'"jump:{c.jump_gen}"', json.dumps(views.reader(c)))   # renamed: comes back empty
        self.assertNotEqual(c.jump_gen, gen0)
        c.on_event({"id": "s:3", "kind": "click"})                      # open another surah
        self.end()
        self.assertEqual(c.reader["s"], 3)
        c.on_event({"id": "play:3:2", "kind": "click"})                 # pressing play brings it back
        self.assertEqual((c.reader["s"], c.reader["start"]), (3, 2))

    def test_follow_into_next_surah(self):
        c = self.c
        c.view = "read"
        c.reader = {"s": 3, "start": 1}
        c.play(3, 7, allow_basmala=False)
        self.end()
        self.assertEqual((c.player["s"], c.reader["s"]), (4, 4))

    def test_toggle_pause_resume(self):
        c = self.c
        c.play(2, 2, allow_basmala=False)
        c.on_audio({"type": "audio", "ev": "playing", "token": c.player["token"], "pos": 0, "len": 1000})
        c.on_event({"id": "pl:toggle", "kind": "click"})
        c.on_audio({"type": "audio", "ev": "paused", "token": c.player["token"], "pos": 400, "len": 1000})
        c.on_event({"id": "pl:toggle", "kind": "click"})
        self.assertEqual(c.engine.calls[-2:], [("pause",), ("resume",)])

    def test_restarts_when_files_are_updated(self):
        c = self.c
        stopped = []
        c.app.stop = lambda: stopped.append(True)
        c.app.log = lambda *a, **k: None
        c._stamp_checked = 0
        c.tick()
        self.assertEqual(stopped, [])
        c._files_stamp = lambda: c._stamp + 10
        c._stamp_checked = 0
        c.tick()
        self.assertEqual(stopped, [True])

    def test_keyboard(self):
        c = self.c
        c.view = "read"
        c.reader = {"s": 2, "start": 4}
        c.on_event({"id": "keys", "kind": "key", "value": {"key": "B"}})
        self.assertTrue(c.store.is_bookmarked(2, 4))
        c.on_event({"id": "keys", "kind": "key", "value": {"key": "Space"}})
        self.assertEqual((c.player["s"], c.player["a"]), (2, 4))


class FavouriteStar(unittest.TestCase):
    def test_star_shows_state_and_only_clicks_toggle(self):
        tmp = tempfile.mkdtemp()
        try:
            c = make_controller(tmp)
            star = views.fav_star(25, False)
            self.assertEqual((star["type"], star["id"]), ("canvas", "fav:25"))
            glyph = star["shapes"][-1]
            self.assertNotIn("fill", glyph)
            self.assertTrue(views.fav_star(25, True)["shapes"][-1]["fill"])
            c.on_event({"id": "fav:25", "kind": "move"})            # not a click: no change
            self.assertNotIn(25, c.store.library["fav_surahs"])
            c.on_event({"id": "fav:25", "kind": "click"})
            self.assertIn(25, c.store.library["fav_surahs"])
            c.on_event({"id": "fav:25", "kind": "click"})
            self.assertNotIn(25, c.store.library["fav_surahs"])
        finally:
            shutil.rmtree(tmp)


class IdleTrim(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.c = make_controller(self.tmp)
        self.calls = []
        main.trim_memory, self._real = (lambda: self.calls.append(1) or True), main.trim_memory

    def tearDown(self):
        main.trim_memory = self._real
        shutil.rmtree(self.tmp)

    def test_trims_once_per_idle_spell(self):
        c = self.c
        c.draw()
        t0 = c.last_active
        self.assertFalse(c.idle_trim(t0 + 10))                 # too soon
        self.assertTrue(c.idle_trim(t0 + main.IDLE_TRIM_S + 1))
        self.assertFalse(c.idle_trim(t0 + 500))                # only once
        c.draw()                                               # activity starts a new spell
        self.assertTrue(c.idle_trim(c.last_active + main.IDLE_TRIM_S + 1))
        self.assertEqual(len(self.calls), 2)

    def test_never_while_playing(self):
        c = self.c
        c.play(2, 13, allow_basmala=False)
        self.assertFalse(c.idle_trim(c.last_active + 10_000))
        self.assertEqual(self.calls, [])

    def test_real_call_is_safe(self):
        self.assertIn(self._real(), (True, False))


class TaskbarAndNotch(unittest.TestCase):
    def setUp(self):
        import taskbar
        self.tb = taskbar
        self.tmp = tempfile.mkdtemp()
        self.c = make_controller(self.tmp)

    def test_popup_never_puts_a_button_in_a_card(self):
        """Fenn draws a button row inside a card taller than it measures it, and sizes
        the popup from that measure, so a button in a card gets cut off."""
        def buttons_in_cards(node, in_card=False):
            hits = []
            if node.get("type") in ("button", "canvas") and in_card:
                hits.append(node.get("id"))
            for ch in node.get("children", []):
                hits += buttons_in_cards(ch, in_card or node.get("type") == "card")
            return hits
        c = self.c
        c.store.mark_read(2, 5)
        c.store.mark_played(36, 13, "aq:ar.test")
        variants = [self.tb.popup(c)[0]]                       # idle, both options
        c.store.library.update(last_read=None, session=None)
        variants.append(self.tb.popup(c)[0])                   # idle, nothing yet
        c.play(2, 3, allow_basmala=False)
        c.on_audio({"type": "audio", "ev": "playing", "token": c.player["token"], "pos": 0, "len": 1000})
        variants.append(self.tb.popup(c)[0])                   # reciting
        for view in variants:
            self.assertEqual(buttons_in_cards(view), [])
        # Fenn measures a row straight in the preview's root short and clips the card (reciting here).
        self.assertNotIn("row", [k.get("type") for k in self.tb.preview(c)["children"]])
        self.assertEqual(self.tb.preview(c)["children"][-1]["type"], "spacer")     # the measure comes up short
        # The same for both popups, whose bottom buttons were clipped.
        for view in variants:
            self.assertNotIn("row", [k.get("type") for k in view["children"]])

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_badge_only_while_reciting(self):
        c = self.c
        self.assertIsNone(self.tb.badge(c))
        c.play(2, 13, allow_basmala=False)
        c.on_audio({"type": "audio", "ev": "playing", "token": c.player["token"], "pos": 0, "len": 5000})
        b = self.tb.badge(c)
        self.assertEqual((b["kind"], b["label"]), ("ring", "2:13"))
        self.assertAlmostEqual(b["progress"], round(13 / 25, 3))
        c.store.settings["notch"] = False
        self.assertIsNone(self.tb.badge(c))
        c.store.settings["notch"] = True
        c._halt()
        self.assertIsNone(self.tb.badge(c))

    def test_bar_and_menu(self):
        c = self.c
        idle = self.tb.bar(c)
        self.assertEqual(idle["segments"][0]["icon"], "book-open-text")
        self.assertNotIn("pl:toggle", [m["id"] for m in idle["menu"]])
        c.play(2, 3, allow_basmala=False)
        c.on_audio({"type": "audio", "ev": "playing", "token": c.player["token"], "pos": 0, "len": 5000})
        seg = self.tb.bar(c)["segments"][0]
        self.assertEqual(seg["text"], "2:3")
        self.assertIn("Surah2", seg["sub"])
        ids = [m["id"] for m in self.tb.bar(c)["menu"]]
        self.assertEqual(ids[:4], ["pl:toggle", "pl:next", "pl:prev", "pl:stop"])
        c.on_event({"id": "pl:next", "kind": "click"})          # a menu pick is a normal event
        self.assertEqual(c.player["a"], 4)

    def test_hide_from_taskbar(self):
        c = self.c
        c.app.show = lambda: None
        import fenn as F
        sent = []
        old = F.emit
        F.emit = sent.append
        try:
            c.on_event({"id": "bar:hide", "kind": "click"})
        finally:
            F.emit = old
        self.assertFalse(c.store.settings["taskbar"])

    def test_square_tile_has_2x2_controls(self):
        c = self.c
        c.app.tile_size, c.app.tile_width, c.app.tile_height = "wide", 104, 104   # what Fenn 0.7 reports
        c.play(2, 3, allow_basmala=False)
        ids = []

        def scan(n):
            if n.get("type") == "button":
                ids.append(n["id"])
            for ch in n.get("children", []):
                scan(ch)
        tile = views.tile(c)
        scan(tile)
        self.assertEqual(ids, ["pl:toggle", "pl:prev", "pl:next"])
        grid = tile["children"][1]
        self.assertEqual((grid["type"], grid["columns"], len(grid["children"])), ("grid", 2, 4))


class Protocol(unittest.TestCase):
    """A real run of main.py over Fenn's stdin/stdout protocol (network optional)."""

    def test_run(self):
        tmp = tempfile.mkdtemp()
        try:
            env = dict(os.environ, FENN_DATA_DIR=tmp, FENN_PLUGIN_ID="quran", PYTHONIOENCODING="utf-8")
            proc = subprocess.Popen([sys.executable, os.path.join(ROOT, "main.py")], cwd=ROOT, env=env,
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                    text=True, encoding="utf-8")
            msgs = [{"type": "hello", "protocol": 1, "theme": {"dark": True, "accent": "#3D8BFF"}},
                    {"type": "page_open"},
                    {"type": "event", "id": "nav:settings", "kind": "click"},
                    {"type": "event", "id": "set:arabic_size", "kind": "change", "value": {"index": 2, "label": "L"}},
                    {"type": "event", "id": "nav:search", "kind": "click"},
                    {"type": "event", "id": "q", "kind": "change", "value": "2:255"},
                    {"type": "shutdown"}]
            out, err = proc.communicate("\n".join(json.dumps(m) for m in msgs) + "\n", timeout=60)
            lines = [json.loads(l) for l in out.splitlines() if l.strip()]
            self.assertEqual(proc.returncode, 0, err)
            self.assertNotIn("Traceback", err)
            types = {l["type"] for l in lines}
            self.assertIn("tile", types)
            self.assertIn("page", types)
            for l in lines:
                if l["type"] in ("tile", "page"):
                    self.assertEqual(walk(l["view"]), [])
            with open(os.path.join(tmp, "settings.json"), encoding="utf-8") as f:
                self.assertEqual(json.load(f)["arabic_size"], 2)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


@unittest.skipUnless(ONLINE, "set QURAN_ONLINE=1 to check the live providers")
class Online(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.client = api.Client(api.Cache(cls.tmp, 50))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_all_114_surahs(self):
        surahs = self.client.surahs()
        self.assertEqual(len(surahs), 114)
        total = 0
        basmala_split = 0
        for s in surahs:
            data = self.client.surah_text(s["n"])
            self.assertEqual(len(data["ayahs"]), s["ayahs"], s["n"])
            self.assertTrue(all(a.strip() for a in data["ayahs"]), s["n"])
            self.assertTrue(all(ARABIC.search(a) for a in data["ayahs"]), s["n"])
            self.assertTrue(all("﻿" not in a for a in data["ayahs"]))
            for ayah in data["ayahs"]:
                check_rtl_lines(self, ayah)
            total += len(data["ayahs"])
            basmala_split += data["basmala"]
            if s["n"] not in (1, 9):
                self.assertTrue(data["basmala"], f"Bismillah not separated in surah {s['n']}")
        self.assertEqual(total, 6236)
        self.assertEqual(basmala_split, 112)

    def test_text_matches_the_source(self):
        """Apart from the separated Bismillah, every ayah is byte-for-byte the provider's text."""
        for n in (2, 9, 36, 95, 97, 114):
            raw = self.client._fetch(f"{api.AQ}/surah/{n}/{api.TEXT_EDITION}")["data"]["ayahs"]
            mine = self.client.surah_text(n)["ayahs"]
            for i, (r, m) in enumerate(zip(raw, mine)):
                r = r["text"].replace("﻿", "")
                if i == 0 and n != 9:
                    self.assertTrue(r.endswith(" " + m), (n, m))
                else:
                    self.assertEqual(r, m)

    def test_translations(self):
        eds = {e["id"]: e for e in self.client.translation_editions()}
        for ed in ("en.sahih", "ta.tamil", "ur.jalandhry", "ml.abdulhameed", "hi.hindi", "id.indonesian"):
            self.assertIn(ed, eds)
            for n in (1, 2, 114):
                tr = self.client.translation(n, ed)
                self.assertEqual(len(tr), len(self.client.surah_text(n)["ayahs"]), (ed, n))

    def test_reciters_and_audio(self):
        reciters = self.client.reciters()
        self.assertGreaterEqual(len(reciters), 30)
        missing = []
        for r in reciters:
            for n in (1, 114):
                urls = self.client.audio_urls(r["id"], n)
                if len(urls) != len(self.client.surah_text(n)["ayahs"]):
                    missing.append((r["id"], n, "count"))
                    continue
                # The player tries each address in turn, so one working address is enough.
                errors = []
                for u in urls[-1]:
                    try:
                        req = urllib.request.Request(u, method="HEAD", headers={"User-Agent": api.UA})
                        with urllib.request.urlopen(req, timeout=30) as resp:
                            if resp.status == 200:
                                break
                            errors.append(resp.status)
                    except Exception as e:
                        errors.append(str(e)[:40])
                else:
                    missing.append((r["id"], n, errors))
        self.assertEqual(missing, [])

    def test_search(self):
        res = self.client.search_text("mercy", "en.sahih")
        self.assertGreater(res["count"], 10)
        res = self.client.search_text("ٱلرَّحْمَٰن")
        self.assertGreater(res["count"], 10)
        self.assertEqual(self.client.search_text("qqqzzzxxyy", "en.sahih")["count"], 0)


if __name__ == "__main__":
    unittest.main()
