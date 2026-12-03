"""Every screen, the mini-player and the tile, built from Fenn's view nodes.

Fenn renderer rules followed here (learned in the Prayer Companion plugin and
checked by tests/test_plugin.py on every screen):
  - `justify` only takes start | center | end.
  - Rows placed in a column end their left part with a spacer, otherwise the
    row stretches to the column's full height.
  - A text node holding Arabic is laid out right to left as a whole, which
    reverses any Latin words or digits inside it. Arabic always sits in its
    own text node: references such as "2:255" are separate nodes.
  - Text inputs need a real width; width=0 means full width only for buttons.
  - Wrapping text never goes in a centre-aligned row.
"""

import unicodedata

import fenn
from store import (ARABIC_SIZES, ARABIC_SIZE_LABELS, SPACINGS, SPEED_LABELS, REPEAT_LABELS,
                   SLEEP_LABELS, PAGE_SIZE, SLEEP_MIN)
import api

GUTTER = 10

# Fenn draws page actions from the right edge inwards, so this list reads
# Home, Saved, Settings from left to right on screen. Search lives on Home.
PAGE_ACTIONS = [
    {"id": "nav:settings", "icon": "gear-six", "tooltip": "Settings"},
    {"id": "nav:bookmarks", "icon": "bookmarks-simple", "tooltip": "Saved: bookmarks, notes, history"},
    {"id": "nav:home", "icon": "house", "tooltip": "Home: all surahs"},
]

SEARCH_W = 562            # points: the Home search box fills the content width
QUICK_SURAHS = (1, 18, 36, 55, 56, 67)    # Al-Faatiha, Al-Kahf, Yaseen, Ar-Rahmaan, Al-Waaqia, Al-Mulk

SPACING_GAPS = [(6, 8, 4), (8, 10, 6), (14, 14, 10)]    # (between ayahs, card padding, inside card)

# Arabic drawn with a real Arabic font (see arabic_font.py). The controller sets
# FONT before each draw; with FONT None, Arabic falls back to text nodes.
FONT = None
INK = {"text": "#EDEDED", "dim": "#A3A3A3", "faint": "#7A7A7A", "accent": "#7C5CFF"}
ARABIC_W = 520             # points: the Arabic image width inside an ayah card


def configure(renderer, dark, accent):
    global FONT
    FONT = renderer
    INK["text"] = "#EDEDED" if dark else "#1B1B1B"
    INK["dim"] = "#A3A3A3" if dark else "#5E5E5E"
    INK["faint"] = "#7A7A7A" if dark else "#8A8A8A"
    if isinstance(accent, str) and len(accent) in (7, 9) and accent.startswith("#"):
        INK["accent"] = accent[:7]


# Small helpers ---------------------------------------------------------------------

def line(left, right=None, gap=8, align="center"):
    parts = list(left) + [fenn.spacer()]
    if isinstance(right, (list, tuple)):
        parts.extend(r for r in right if r is not None)
    elif right is not None:
        parts.append(right)
    return fenn.row(parts, gap=gap, align=align)


def caption(value, color="dim", bold=None):
    return fenn.text(value, size="small", color=color, bold=bold)


def note(value, color="dim"):
    if api.is_arabic(value):              # Urdu and other right-to-left translations
        return rtl_block(value, "small", color, align="end")
    return fenn.text(value, size="small", color=color, wrap=True)


def card(children, gap=8, padding=12):
    return fenn.card([c for c in children if c is not None], padding=padding, gap=gap)


# Right-to-left line breaking ------------------------------------------------------
#
# Seen in Fenn 0.7.0: when a right-to-left text node wraps, its lines come out in
# reverse order (the start of an ayah lands on the last line). So the plugin
# breaks Arabic-script text into lines itself and gives every line its own
# non-wrapping node, stacked top to bottom in reading order.
#
# Widths are estimated from the number of letters (diacritics and Quranic marks
# take no width). Pixels per letter were measured on screen in Fenn's own font
# (Segoe UI) and rounded up by about 15%, so a line always fits; a line that
# comes out a little short is harmless, a line that overflows is not.
PX_PER_LETTER = {"small": 5.0, "body": 6.2, "title": 7.6, "big": 13.5, "huge": 20.0}
LINE_BUDGET = 455          # pixels of text per line inside a card on the 600-wide page


def _letters(word):
    return sum(1 for ch in word if not unicodedata.category(ch).startswith("M"))


def rtl_lines(text, size):
    """Splits text at spaces into lines that fit; joining them with spaces gives
    back the exact text. Words without letters (pause marks such as U+06DA)
    always stay on the line of the word before them."""
    per = PX_PER_LETTER.get(size, 8.0)
    lines, cur, width = [], [], 0.0
    for word in text.split(" "):
        w = (_letters(word) + 1) * per
        if cur and _letters(word) and width + w > LINE_BUDGET:
            lines.append(" ".join(cur))
            cur, width = [], 0.0
        cur.append(word)
        width += w
    if cur:
        lines.append(" ".join(cur))
    return lines


def rtl_block(value, size, color=None, align="end"):
    return fenn.column([fenn.text(line, size=size, color=color, wrap=False) for line in rtl_lines(value, size)],
                       align=align, gap=2)


def _ink(color):
    return INK.get(color or "text", INK["text"])


def arabic(value, size="title", color=None, align="end", width=ARABIC_W):
    """Arabic in the chosen Arabic font (an image), right-aligned or centred.
    Falls back to Segoe UI text nodes broken into lines in reading order."""
    if FONT is not None:
        im = FONT.image(value, size, _ink(color), width=width, align="center" if align == "center" else "right")
        if im:
            return fenn.column([fenn.image(base64=im["b64"], width=im["w"], height=im["h"])], align=align)
    return rtl_block(value, size, color, align=align)


def arabic_name(value, size="title", color=None):
    """A short Arabic name (one line, its natural width)."""
    if FONT is not None:
        im = FONT.image(value, size, _ink(color), width=None)
        if im:
            return fenn.image(base64=im["b64"], width=im["w"], height=im["h"])
    return fenn.text(value, size=size, color=color)


def fav_star(s, fav):
    """A favourite toggle that shows its state: a filled yellow star when the surah is a
    favourite, an outline star when not. Fenn's buttons can't fill their icon, so this is
    a small clickable canvas (a click arrives as an event with id "fav:<s>")."""
    return fenn.canvas(28, [fenn.circle(14, 14, 14, fill="#FFFFFF14"),
                            fenn.glyph(14, 14, "star", size=18, color="yellow" if fav else "dim",
                                       fill=True if fav else None)],
                       width=28, id=f"fav:{s}",
                       tooltip="Favourite · click to remove" if fav else "Add to favourites")


def header(title, subtitle=None, icon="book-open-text", back=False, right=None):
    words = [fenn.text(title, size="title", bold=True)]
    if subtitle:
        words.append(caption(subtitle))
    left = []
    if back:
        left.append(fenn.button("nav:back", icon="caret-left", tooltip="Back"))
    else:
        left.append(fenn.icon(icon, size=24, color="accent", fill=True))
    left.append(fenn.column(words, gap=0))
    return line(left, right, gap=10)


def section(title, icon=None, right=None):
    parts = [fenn.icon(icon, size=16, color="accent")] if icon else []
    parts.append(fenn.text(title, bold=True))
    return line(parts, right, gap=6)


def banner(icon, title, detail="", color="orange", action=None):
    body = [line([fenn.icon(icon, size=18, color=color), fenn.text(title, bold=True)]),
            note(detail or "")]
    if action is not None:
        body.append(line([action]))
    return card(body)


def loading(label="Loading…"):
    return card([line([fenn.icon("circle-notch", size=18, color="accent"), fenn.text(label, color="dim")])])


def mmss(ms):
    s = max(0, int(ms // 1000))
    return f"{s // 60}:{s % 60:02d}"


def surah_name(c, n):
    s = c.surah(n)
    return s["en"] if s else f"Surah {n}"


def reciter_name(c, rid):
    r = c.reciter(rid)
    if not r:
        return "Reciter"
    return r["name"] + (f" ({r['style']})" if r.get("style") else "") + (" · alt." if r.get("alt") else "")


def page_root(c, scroll_id, blocks, keys=False, mini=True):
    """The mini-player on top, then the scrolling content.

    Seen in Fenn 0.7.0: a scrolling column takes all the height left in its
    parent, so anything placed after it is pushed out of view. Fixed parts
    (the keyboard catcher and the mini-player) therefore go before it.
    """
    body = fenn.column([b for b in blocks if b is not None], gap=12, justify="start")
    scroller = fenn.column([fenn.row([body, fenn.spacer(size=GUTTER)])], scroll=True,
                           justify="start", id=scroll_id)
    parts = []
    if keys:
        parts.append(fenn.canvas(1, [], width=1, id="keys", keys=True))
    bar = mini_player(c) if mini else None
    if bar is not None:
        parts.append(bar)
    parts.append(scroller)
    return fenn.column(parts, gap=8, justify="start")


# Mini-player and tile ----------------------------------------------------------------

def _player_line(c):
    p = c.player
    state = p["state"]
    name = surah_name(c, p["s"])
    title = f"{name} · {p['s']}:{p['a']}" if not p.get("basmala") else f"{name} · Bismillah"
    if state == "loading" or p.get("buffering"):
        sub = "Loading…"
    elif state == "error":
        sub = p.get("error") or "Playback stopped"
    elif state == "paused":
        sub = "Paused · " + reciter_name(c, p["reciter"])
    elif state == "playing":
        sub = reciter_name(c, p["reciter"])
    else:
        sub = "Resume · " + reciter_name(c, p["reciter"])
    extras = []
    if c.sleep_label():
        extras.append(c.sleep_label())
    if p.get("range_on") and p.get("range"):
        extras.append(f"Loop {p['range'][0]}–{p['range'][1]}")
    if c.store.settings["repeat"]:
        extras.append("Repeat " + REPEAT_LABELS[c.store.settings["repeat"]])
    if extras:
        sub += " · " + " · ".join(extras)
    return title, sub


def mini_player(c):
    p = c.player
    if not p["s"]:
        return None
    title, sub = _player_line(c)
    playing = p["state"] in ("playing", "loading")
    main_btn = (fenn.button("pl:retry", icon="arrow-clockwise", primary=True, tooltip="Retry")
                if p["state"] == "error" else
                fenn.button("pl:toggle", icon="pause" if playing else "play", primary=True,
                            tooltip="Pause (Space)" if playing else "Play (Space)"))
    row = line([main_btn, fenn.column([fenn.text(title, bold=True, wrap=False),
                                       caption(sub)], gap=0)],
               [fenn.button("pl:prev", icon="skip-back", tooltip="Previous ayah"),
                fenn.button("pl:next", icon="skip-forward", tooltip="Next ayah"),
                fenn.button("nav:listen", icon="headphones", tooltip="Listening mode")])
    frac = (p["pos"] / p["len"]) if p["len"] else 0
    return card([row, fenn.progress(min(1.0, max(0.0, frac)), color="accent")], gap=6, padding=8)


def _tile_controls(c, big=False):
    """Previous, play/pause and next, centred (spacers on both sides keep the row short)."""
    p = c.player
    playing = p["state"] in ("playing", "loading")
    main = (fenn.button("pl:retry", icon="arrow-clockwise", primary=True, tooltip="Retry")
            if p["state"] == "error" else
            fenn.button("pl:toggle", icon="pause" if playing else "play", primary=True,
                        tooltip="Pause" if playing else "Play"))
    return fenn.row([fenn.spacer(), fenn.button("pl:prev", icon="skip-back", tooltip="Previous ayah"), main,
                     fenn.button("pl:next", icon="skip-forward", tooltip="Next ayah"), fenn.spacer()],
                    gap=10 if big else 4, align="center")


def tile(c):
    """Four shapes, chosen from the size Fenn reports:
      - square (about 104 x 104 in the notch grid): the surah on top, then a 2x2
        grid of the ayah ring, play/pause, previous and next;
      - large (wide and tall): info on top, the three controls in a row below;
      - wide (one row): info, then the controls;
      - anything smaller: info only."""
    p = c.player
    width = getattr(c.app, "tile_width", None) or 0
    height = getattr(c.app, "tile_height", None) or 0
    narrow = width < 240
    square = narrow and height >= 90
    large = not narrow and height >= 120
    live = p["s"] and p["state"] in ("playing", "loading", "paused", "error")
    if live:
        frac = (p["pos"] / p["len"]) if p["len"] else 0
        state = {"loading": "Loading", "paused": "Paused", "error": "Stopped"}.get(p["state"], "Playing")
        ref = "Bismillah" if p.get("basmala") else f"{p['s']}:{p['a']}"
        color = "orange" if p["state"] == "error" else "accent"
        ring_label = "" if p.get("basmala") else str(p["a"])
        if square:
            playing = p["state"] in ("playing", "loading")
            main = (fenn.button("pl:retry", icon="arrow-clockwise", primary=True, width=0, tooltip="Retry")
                    if p["state"] == "error" else
                    fenn.button("pl:toggle", icon="pause" if playing else "play", primary=True, width=0,
                                tooltip=("Pause " if playing else "Play ") + ref))
            # 2x2: the ring and play/pause on top, previous and next below, as even
            # full-width buttons so the grid stays balanced.
            return fenn.column([
                fenn.text(surah_name(c, p["s"]), size="small", bold=True, wrap=False),
                fenn.grid(2, [fenn.column([fenn.ring(frac, size=28, color=color, label=ring_label,
                                                     tooltip=f"{ref} · {state}")], align="center"),
                              main,
                              fenn.button("pl:prev", icon="skip-back", width=0, tooltip="Previous ayah"),
                              fenn.button("pl:next", icon="skip-forward", width=0, tooltip="Next ayah")], gap=4),
            ], gap=6, align="center", justify="center")
        info = fenn.row([
            fenn.ring(frac, size=38 if large else 34, color=color, label=ring_label),
            fenn.column([fenn.text(surah_name(c, p["s"]), bold=True, wrap=False),
                         caption(f"{ref} · {state}")], gap=0),
            fenn.spacer(),
        ], gap=8, align="center")
        if large:
            return fenn.column([info, _tile_controls(c, big=True)], gap=12, justify="center")
        if narrow:
            return info
        return fenn.row([info, _tile_controls(c)], gap=8, align="center")
    last = c.store.library["last_read"]
    ses = c.store.library["session"]
    title, sub = ("Quran", "Read and listen")
    if last:
        title, sub = surah_name(c, last[0]), f"Continue at {last[0]}:{last[1]}"
    if square:
        # Where you left off, then Read and Play side by side (whichever apply).
        if ses and not last:
            name, where = surah_name(c, ses["s"]), f"Ayah {ses['a']}"
        elif last:
            name, where = surah_name(c, last[0]), f"Ayah {last[1]}"
        else:
            name, where = "Quran", "Read and listen"
        btns = []
        if last or not ses:
            btns.append(fenn.button("tile:read", icon="book-open", width=0, primary=not ses,
                                    tooltip="Continue reading" if last else "Open Quran"))
        if ses:
            btns.append(fenn.button("resume", icon="play", width=0, primary=True,
                                    tooltip=f"Resume listening · {surah_name(c, ses['s'])} {ses['s']}:{ses['a']}"))
        return fenn.column([
            fenn.row([fenn.icon("book-open-text", size=14, color="accent", fill=True),
                      caption("Quran", color="accent", bold=True), fenn.spacer()], gap=4, align="center"),
            fenn.column([fenn.text(name, size="small", bold=True, wrap=False), caption(where)], gap=0),
            fenn.grid(len(btns), btns, gap=4),
        ], gap=6, justify="center")
    info = fenn.row([
        fenn.icon("book-open-text", size=28, color="accent", fill=True),
        fenn.column([fenn.text(title, bold=True, wrap=False), caption(sub)], gap=0),
        fenn.spacer(),
    ], gap=8, align="center")
    if large and (ses or last):
        btn = (fenn.button("resume", "Resume", icon="play", primary=True) if ses else
               fenn.button("tile:read", "Read", icon="book-open", primary=True))
        return fenn.column([info, fenn.row([fenn.spacer(), btn, fenn.spacer()], align="center")],
                           gap=12, justify="center")
    return info


# Home: surah list ---------------------------------------------------------------------

def _surah_item(s, selected=False, prefix="s"):
    return fenn.item(f"{prefix}:{s['n']}", f"{s['n']}. {s['en']}",
                     subtitle=f"{s['meaning']} · {s['ayahs']} ayahs · {s['place']}",
                     trailing=s["ar"], selected=selected or None)


def home(c):
    q = c.home_query.strip()
    blocks = [line([fenn.text_input("hq", c.home_query, hint="Search a surah, 2:255 or any word",
                                    width=SEARCH_W - 34 if q else SEARCH_W, live=True)],
                   fenn.button("hq:clear", icon="x", tooltip="Clear") if q else None, gap=6)]
    if c.errors.get("surahs"):
        blocks.append(banner("wifi-slash", "Couldn't load the surah list", c.errors["surahs"],
                             action=fenn.button("retry:surahs", "Retry", icon="arrow-clockwise")))
        return page_root(c, "home", blocks)
    if not c.surahs:
        blocks.append(loading("Loading the surah list…"))
        return page_root(c, "home", blocks)
    if q:
        return page_root(c, "home:q", blocks + _home_results(c, q))
    lib = c.store.library
    ses = lib["session"]
    rows = []
    if lib["last_read"]:
        s, a = lib["last_read"]
        rows.append(line([fenn.icon("book-open-text", size=20, color="accent", fill=True),
                          fenn.column([fenn.text("Continue reading", bold=True),
                                       caption(f"{surah_name(c, s)} · Ayah {a}")], gap=0)],
                         [fenn.button(f"go:{s}:{a}", "Read", icon="book-open", primary=True)]))
    if ses and not c.player["s"]:
        rows.append(line([fenn.icon("headphones", size=20, color="accent", fill=True),
                          fenn.column([fenn.text("Resume listening", bold=True),
                                       caption(f"{surah_name(c, ses['s'])} · Ayah {ses['a']}")], gap=0)],
                         [fenn.button("resume", "Play", icon="play")]))
    if rows:
        blocks.append(card(rows, gap=10, padding=10))
    blocks.append(section("Quick open", "lightning"))
    blocks.append(fenn.grid(3, [fenn.button(f"s:{n}", surah_name(c, n), width=0, tooltip=f"Surah {n}")
                                for n in QUICK_SURAHS], gap=6))
    if lib["fav_surahs"]:
        blocks.append(section("Favourites", "star"))
        blocks.append(fenn.list_view([_surah_item(c.surahs[n - 1], prefix="s") for n in lib["fav_surahs"]]))
    blocks.append(section("All surahs", "list-bullets"))
    blocks.append(fenn.list_view([_surah_item(s, selected=(s["n"] == c.reader["s"])) for s in c.surahs]))
    return page_root(c, "home", blocks)


def _home_results(c, q):
    """Live results while typing on Home: a reference, matching surahs, and full-text search."""
    out = []
    ref = api.parse_ref(q, c.surahs)
    if ref:
        s, a = ref
        out.append(fenn.list_view([fenn.item(f"go:{s}:{a or 1}",
                                             f"Go to {surah_name(c, s)}, ayah {a}" if a else f"Open {surah_name(c, s)}",
                                             icon="arrow-right")]))
    names = api.find_surahs(c.surahs or [], q)[:12]
    if names:
        out += [section("Surahs", "list-bullets"), fenn.list_view([_surah_item(s) for s in names])]
    if len(q) >= 2 and not ref:
        out.append(fenn.list_view([fenn.item("hq:search", f"Search the Quran for “{q}”",
                                             subtitle="Arabic words, or words in your translation · Enter",
                                             icon="magnifying-glass")]))
    if not out:
        out.append(note("Type a little more…"))
    return out


# Reader --------------------------------------------------------------------------------

def _ayah_card(c, s, a, text, translations, active):
    st = c.store.settings
    _, pad, inner = SPACING_GAPS[st["spacing"]]
    bm = c.store.is_bookmarked(s, a)
    note_text = c.store.note(s, a)
    left = [fenn.text(f"{s}:{a}", size="small", color="accent", bold=True)]
    if active:
        left.append(fenn.icon("speaker-high", size=14, color="accent", fill=True))
    if bm:
        left.append(fenn.icon("bookmark-simple", size=14, color="yellow", fill=True))
    if a in c.text_meta(s).get("sajda", []):
        left.append(caption("Sajdah", "orange", True))
    playing_this = active and c.player["state"] in ("playing", "loading")
    buttons = [fenn.button(f"play:{s}:{a}", icon="pause" if playing_this else "play",
                           tooltip="Pause" if playing_this else "Listen from here")]
    if bm or note_text:
        buttons.append(fenn.button(f"note:{s}:{a}", icon="note-pencil",
                                   tooltip="Edit note" if note_text else "Add a note"))
    buttons.append(fenn.button(f"bm:{s}:{a}", icon="bookmark-simple",
                               tooltip="Remove bookmark" if bm else "Bookmark (B)"))
    kids = [line(left, buttons, gap=4),
            arabic(text, ARABIC_SIZES[st["arabic_size"]], "accent" if active else None)]
    for value in translations:
        kids.append(note(value, "text" if active else "dim"))
    if note_text:
        kids.append(note("Note: " + note_text, "yellow"))
    return card(kids, gap=inner, padding=pad)


def reader(c):
    s = c.reader["s"]
    meta = c.surah(s)
    fav = s in c.store.library["fav_surahs"]
    p = c.player
    surah_playing = p["s"] == s and p["state"] in ("playing", "loading")
    right = [
        arabic_name(meta["ar"], "body") if meta else None,
        fav_star(s, fav),
        fenn.button("pl:surah" if not surah_playing else "pl:toggle",
                    "Pause" if surah_playing else "Play",
                    icon="pause" if surah_playing else "play", primary=True,
                    tooltip="Pause" if surah_playing else "Listen to the whole surah"),
    ]
    sub = f"{meta['meaning']} · {meta['ayahs']} ayahs · {meta['place']}" if meta else None
    blocks = [header(f"{s}. {meta['en']}" if meta else f"Surah {s}", sub, back=True, right=right)]
    key = f"text:{s}"
    if c.errors.get(key):
        blocks.append(banner("wifi-slash", "Couldn't load this surah", c.errors[key],
                             action=fenn.button(f"retry:{key}", "Retry", icon="arrow-clockwise")))
        return page_root(c, f"read:{s}", blocks)
    data = c.text.get(s)
    if not data:
        blocks.append(loading("Loading the surah…"))
        return page_root(c, f"read:{s}", blocks)
    st = c.store.settings
    total = len(data["ayahs"])
    start = max(1, min(c.reader["start"], total))
    end = min(total, start + PAGE_SIZE - 1)
    if total > PAGE_SIZE:
        blocks.append(line([caption(f"Ayahs {start}–{end} of {total}")],
                           [fenn.text_input("jump", "", hint="Go to ayah", width=96),
                            fenn.button("page:prev", icon="caret-left", tooltip="Previous ayahs"),
                            fenn.button("page:next", icon="caret-right", tooltip="Next ayahs")], gap=6))
    if start == 1 and data.get("basmala") and c.basmala_text:
        active = p["s"] == s and p.get("basmala")
        blocks.append(arabic(c.basmala_text, ARABIC_SIZES[st["arabic_size"]],
                             "accent" if active else "dim", align="center"))
    trs = c.active_translations(s) if st["show_translation"] else []
    ayahs = []
    for a in range(start, end + 1):
        lines = [t[a - 1] for t in trs if t and len(t) >= a]
        active = p["s"] == s and p["a"] == a and not p.get("basmala") and p["state"] != "idle"
        ayahs.append(_ayah_card(c, s, a, data["ayahs"][a - 1], lines, active))
    gap_between = SPACING_GAPS[st["spacing"]][0]
    blocks.append(fenn.column(ayahs, gap=gap_between))
    for ed, err in c.translation_errors(s):
        blocks.append(banner("translate", f"Translation unavailable: {ed}", err,
                             action=fenn.button(f"retry:tr:{ed}:{s}", "Retry", icon="arrow-clockwise")))
    nav = []
    if start > 1:
        nav.append(fenn.button("page:prev", "Previous", icon="caret-left"))
    if end < total:
        nav.append(fenn.button("page:next", "Next ayahs", icon="caret-right", primary=True))
    elif s < 114:
        nav.append(fenn.button(f"s:{s + 1}", f"Next surah: {surah_name(c, s + 1)}", icon="arrow-right"))
    if nav:
        blocks.append(line(nav[:-1], nav[-1]) if len(nav) > 1 else line([], nav[0]))
    blocks.append(note(c.attribution(s), "faint"))
    return page_root(c, f"read:{s}:{start}", blocks, keys=True)


# Listening mode ---------------------------------------------------------------------------

def _listen_player(c):
    """Progress, time and five even buttons, at the top of listening mode."""
    p = c.player
    s, a = p["s"], p["a"]
    playing = p["state"] in ("playing", "loading")
    if p["state"] == "error":
        main = fenn.button("pl:retry", icon="arrow-clockwise", primary=True, width=0, tooltip="Retry")
    else:
        main = fenn.button("pl:toggle", icon="pause" if playing else "play", primary=True, width=0,
                           tooltip="Pause (Space)" if playing else "Play (Space)")
    total = c.ayah_count(s) or 0
    where = "Bismillah" if p.get("basmala") else f"Ayah {a}" + (f" of {total}" if total else "")
    state = ("Loading…" if p["state"] == "loading" or p.get("buffering") else
             "Paused" if p["state"] == "paused" else "Stopped" if p["state"] == "error" else "Playing")
    kids = [fenn.progress(min(1.0, p["pos"] / p["len"]) if p["len"] else 0, color="accent"),
            line([caption(f"{state} · {where}")],
                 caption(f"{mmss(p['pos'])} / {mmss(p['len'])}" if p["len"] else "")),
            fenn.grid(5, [fenn.button("pl:stop", icon="stop", width=0, tooltip="Stop and release audio"),
                          fenn.button("pl:prev", icon="skip-back", width=0, tooltip="Previous ayah (Left)"),
                          main,
                          fenn.button("pl:next", icon="skip-forward", width=0, tooltip="Next ayah (Right)"),
                          fenn.button(f"go:{s}:{a}", icon="book-open", width=0, tooltip="Open in reading mode")],
                      gap=6)]
    if p["state"] == "error":
        kids.append(note(p.get("error") or "Playback stopped.", "orange"))
    return card(kids, gap=6, padding=10)


def listen(c):
    p = c.player
    st = c.store.settings
    blocks = []
    if not p["s"]:
        blocks.append(header("Listening", "Nothing playing yet", back=True))
        blocks.append(card([note("Open a surah and press play, or resume your last session from the surah list.")]))
        return page_root(c, "listen", blocks)
    s, a = p["s"], p["a"]
    meta = c.surah(s)
    blocks.append(header(f"{s}. {meta['en']}" if meta else f"Surah {s}",
                         reciter_name(c, p["reciter"]), back=True,
                         right=[arabic_name(meta["ar"], "title") if meta else None]))
    blocks.append(_listen_player(c))
    data = c.text.get(s)
    size = ARABIC_SIZES[min(len(ARABIC_SIZES) - 1, st["arabic_size"] + 1)]
    if data:
        trs = c.active_translations(s) if st["show_translation"] else []
        if p.get("basmala") and c.basmala_text:
            blocks.append(card([caption("Bismillah", "accent", True),
                                arabic(c.basmala_text, size, "accent", align="center")]))
        else:
            kids = [line([fenn.text(f"{s}:{a}", size="small", color="accent", bold=True),
                          fenn.icon("speaker-high", size=14, color="accent", fill=True)],
                         fenn.button(f"bm:{s}:{a}", icon="bookmark-simple",
                                     tooltip="Remove bookmark" if c.store.is_bookmarked(s, a) else "Bookmark")),
                    arabic(data["ayahs"][a - 1], size, "accent")]
            for t in trs:
                if t and len(t) >= a:
                    kids.append(note(t[a - 1], "text"))
            blocks.append(card(kids, padding=14))
        nxt = [n for n in range(a + (0 if p.get("basmala") else 1), min(len(data["ayahs"]), a + 2) + 1)]
        for n in nxt:
            blocks.append(card([caption(f"{s}:{n}"), arabic(data["ayahs"][n - 1], ARABIC_SIZES[st["arabic_size"]], "dim")],
                               padding=10, gap=4))
    elif c.errors.get(f"text:{s}"):
        blocks.append(banner("wifi-slash", "Couldn't load the text", c.errors[f"text:{s}"],
                             action=fenn.button(f"retry:text:{s}", "Retry", icon="arrow-clockwise")))
    else:
        blocks.append(loading())

    blocks.append(card([
        caption("Repeat each ayah", "text", True), fenn.chips("set:repeat", REPEAT_LABELS, st["repeat"]),
        caption("Speed", "text", True), fenn.chips("set:speed", SPEED_LABELS, st["speed"]),
    ]))
    blocks.append(line([fenn.button("listen:more", "Fewer options" if c.listen_more else "More options",
                                    icon="caret-up" if c.listen_more else "caret-down")],
                       fenn.button("nav:reciters", "Change reciter", icon="microphone-stage")))
    if not c.listen_more:
        return page_root(c, "listen", blocks, keys=True, mini=False)
    blocks.append(card([
        caption("Volume", "text", True), fenn.slider("set:volume", round(st["volume"], 2), 0, 1, 0.05),
        caption("Sleep timer", "text", True), fenn.chips("set:sleep", SLEEP_LABELS, c.sleep_index),
    ]))
    rng = p.get("range") or [a, a]
    total = meta["ayahs"] if meta else 286
    blocks.append(card([
        line([fenn.column([fenn.text("Repeat a range"),
                           caption(f"Loops ayahs {rng[0]}–{rng[1]} of this surah")], gap=0)],
             fenn.toggle("range:on", bool(p.get("range_on")))),
        line([caption("From"), fenn.text_input("range:from", str(rng[0]), hint="1", width=70),
              caption("to"), fenn.text_input("range:to", str(rng[1]), hint=str(total), width=70)],
             caption("Press Enter to set")),
    ]))
    blocks.append(card([
        line([fenn.column([fenn.text("Play continuously"), caption("Moves on to the next ayah by itself")], gap=0)],
             fenn.toggle("set:continuous", st["continuous"])),
        line([fenn.column([fenn.text("Continue to the next surah"), caption("At the end of a surah")], gap=0)],
             fenn.toggle("set:auto_next_surah", st["auto_next_surah"])),
    ]))
    return page_root(c, "listen", blocks, keys=True, mini=False)   # one scroll position: the current ayah is always on top


# Reciters ----------------------------------------------------------------------------------

def reciters(c):
    st = c.store.settings
    blocks = [header("Reciters", "Streamed verse by verse, never downloaded in full", back=True)]
    if c.errors.get("reciters"):
        blocks.append(banner("wifi-slash", "Couldn't load reciters", c.errors["reciters"],
                             action=fenn.button("retry:reciters", "Retry", icon="arrow-clockwise")))
        return page_root(c, "reciters", blocks)
    if c.reciters is None:
        blocks.append(loading("Loading reciters…"))
        return page_root(c, "reciters", blocks)
    cur = c.reciter(st["reciter"])
    fav = st["reciter"] in st["fav_reciters"]
    if cur:
        blocks.append(card([
            line([fenn.icon("microphone-stage", size=20, color="accent", fill=True),
                  fenn.column([fenn.text(reciter_name(c, cur["id"]), bold=True),
                               caption(_reciter_detail(cur))], gap=0)],
                 fenn.button("rfav", "Unfavourite" if fav else "Favourite", icon="star")),
        ]))
    blocks.append(fenn.text_input("rq", c.reciter_query, hint="Search reciters", width=360, live=True))
    q = api.normalise_latin(c.reciter_query)
    shown = [r for r in c.reciters if not q or q in api.normalise_latin(r["name"] + (r.get("style") or ""))]
    favs = [r for r in shown if r["id"] in st["fav_reciters"]]
    rec = [r for r in shown if r["kind"] == "recitation" and r["id"] not in st["fav_reciters"]]
    tr = [r for r in shown if r["kind"] != "recitation" and r["id"] not in st["fav_reciters"]]

    def items(rs):
        return [fenn.item(f"rec:{r['id']}", reciter_name(c, r["id"]), subtitle=_reciter_detail(r),
                          icon="star" if r["id"] in st["fav_reciters"] else "microphone",
                          selected=(r["id"] == st["reciter"]) or None) for r in rs]
    if favs:
        blocks += [section("Favourites", "star"), fenn.list_view(items(favs))]
    if rec:
        blocks += [section("Quran recitations", "microphone-stage"), fenn.list_view(items(rec))]
    if tr:
        blocks += [section("Translation audio", "translate"), fenn.list_view(items(tr))]
    if not shown:
        blocks.append(note("No reciter matches that search."))
    blocks.append(note("Audio streams from AlQuran Cloud (cdn.islamic.network) and Quran.com "
                       "(verses.quran.com, quranicaudio.com mirrors). All 114 surahs, verse by verse.", "faint"))
    return page_root(c, "reciters", blocks)


def _reciter_detail(r):
    bits = [r.get("style") or ("Recitation" if r["kind"] == "recitation" else
                               "Translation · " + api.LANG_NAMES.get(r["lang"], r["lang"]))]
    if r["id"].startswith("aq:"):
        bits.append("Up to 128 kbps, with a 64 kbps fallback")
    bits.append(r["provider"])
    return " · ".join(bits)


# Translations ------------------------------------------------------------------------------

def translations(c):
    st = c.store.settings
    blocks = [header("Translations", "Pick up to 4 · shown under the Arabic", back=True),
              card([line([fenn.column([fenn.text("Show translations"),
                                       caption("Turn off for Arabic only")], gap=0)],
                         fenn.toggle("set:show_translation", st["show_translation"]))])]
    if c.errors.get("tr-editions"):
        blocks.append(banner("wifi-slash", "Couldn't load translations", c.errors["tr-editions"],
                             action=fenn.button("retry:tr-editions", "Retry", icon="arrow-clockwise")))
        return page_root(c, "translations", blocks)
    if c.tr_editions is None:
        blocks.append(loading("Loading translations…"))
        return page_root(c, "translations", blocks)
    for code, lang in api.TRANSLATION_LANGS:
        eds = [e for e in c.tr_editions if e["lang"] == code]
        if not eds:
            continue
        rows = [section(lang, "translate")]
        for e in eds:
            rows.append(line([fenn.column([fenn.text(e["name"]), caption(e["id"])], gap=0)],
                             fenn.toggle(f"tr:{e['id']}", e["id"] in st["translations"])))
        blocks.append(card(rows))
    blocks.append(note("Translations are published by Tanzil.net and served by AlQuran Cloud. "
                       "Each one is shown exactly as published, with its translator's name.", "faint"))
    return page_root(c, "translations", blocks)


# Search ------------------------------------------------------------------------------------

def search(c):
    sr = c.search_state
    blocks = [header("Search", "Surah names, 2:255, Arabic words or translation words", back=True),
              fenn.text_input("q", sr["q"], hint="Type, then press Enter to search the text", width=440, live=True)]
    q = sr["q"].strip()
    if not q:
        blocks.append(note("Examples: Yaseen · 36 · 2:255 · mercy · or any Arabic word"))
        return page_root(c, "search", blocks)
    ref = api.parse_ref(q, c.surahs)
    if ref:
        s, a = ref
        blocks.append(fenn.list_view([fenn.item(f"go:{s}:{a or 1}",
                                                f"Go to {surah_name(c, s)} {s}:{a}" if a else f"Open {surah_name(c, s)}",
                                                icon="arrow-right")]))
    names = api.find_surahs(c.surahs or [], q)[:12]
    if names:
        blocks += [section("Surahs", "list-bullets"), fenn.list_view([_surah_item(s) for s in names])]
    if sr["status"] == "loading":
        blocks.append(loading("Searching…"))
    elif sr["status"] == "error":
        blocks.append(banner("wifi-slash", "Search failed", sr["error"],
                             action=fenn.button("search:go", "Retry", icon="arrow-clockwise")))
    elif sr["status"] == "done" and sr["results"] is not None:
        res = sr["results"]
        label = "Arabic text" if res["edition"] == api.SEARCH_AR_EDITION else c.edition_name(res["edition"])
        blocks.append(section(f"{res['count']} ayahs in {label}", "magnifying-glass"))
        if res["matches"]:
            items = []
            for m in res["matches"]:
                snippet = m["text"] if len(m["text"]) <= 110 else m["text"][:107].rsplit(" ", 1)[0] + "…"
                items.append(fenn.item(f"go:{m['s']}:{m['a']}", f"{surah_name(c, m['s'])} {m['s']}:{m['a']}",
                                       subtitle=snippet))
            blocks.append(fenn.list_view(items))
            if res["count"] > len(res["matches"]):
                blocks.append(note(f"Showing the first {len(res['matches'])}. Add more words to narrow it down."))
        else:
            blocks.append(note("No ayahs found."))
    elif not ref and not names:
        blocks.append(note("Press Enter to search the Quran text"
                           + ("" if api.is_arabic(q) else f" in {c.edition_name(c.search_edition())}") + "."))
    return page_root(c, "search", blocks)


# Bookmarks, notes and history ---------------------------------------------------------------

def bookmarks(c):
    blocks = [header("Saved", "Bookmarks, notes and favourites", back=True,
                     right=fenn.button("nav:history", "History", icon="clock-counter-clockwise"))]
    bms = c.store.bookmarks()
    if not bms:
        blocks.append(card([note("No bookmarks yet. Use the bookmark button on any ayah to save it here; "
                                 "notes you add are kept with it.")]))
    else:
        items = []
        for s, a, text, _ in bms:
            items.append(fenn.item(f"go:{s}:{a}", f"{surah_name(c, s)} {s}:{a}",
                                   subtitle=("Note: " + text) if text else "Bookmarked ayah",
                                   icon="note" if text else "bookmark-simple"))
        blocks += [section(f"Bookmarks ({len(bms)})", "bookmark-simple"), fenn.list_view(items)]
    fav = c.store.library["fav_surahs"]
    if fav and c.surahs:
        blocks += [section("Favourite surahs", "star"),
                   fenn.list_view([_surah_item(c.surahs[n - 1]) for n in fav])]
    return page_root(c, "bookmarks", blocks)


def _when(t, now):
    import time as _t
    d = now - t
    if d < 90:
        return "just now"
    if d < 3600:
        return f"{int(d // 60)} min ago"
    if d < 86400:
        return f"{int(d // 3600)} h ago"
    return _t.strftime("%d %b", _t.localtime(t))


def history(c, now):
    lib = c.store.library
    blocks = [header("History", "Recent reading and listening", back=True,
                     right=fenn.button("hist:clear", "Clear", icon="trash"))]
    if lib["recent_played"]:
        blocks += [section("Recently played", "headphones"), fenn.list_view([
            fenn.item(f"playfrom:{it['s']}:{it['a']}", f"{surah_name(c, it['s'])} {it['s']}:{it['a']}",
                      subtitle=f"{reciter_name(c, it['reciter'])} · {_when(it['t'], now)}", icon="play")
            for it in lib["recent_played"]])]
    if lib["recent_read"]:
        blocks += [section("Recently read", "book-open-text"), fenn.list_view([
            fenn.item(f"go:{it['s']}:{it['a']}", f"{surah_name(c, it['s'])} {it['s']}:{it['a']}",
                      subtitle=_when(it["t"], now), icon="book-open")
            for it in lib["recent_read"]])]
    if lib["history"]:
        blocks += [section("Timeline", "clock-counter-clockwise"), fenn.list_view([
            fenn.item(f"go:{it['s']}:{it['a']}",
                      ("Listened · " if it["kind"] == "play" else "Read · ") + f"{surah_name(c, it['s'])} {it['s']}:{it['a']}",
                      subtitle=_when(it["t"], now), icon="headphones" if it["kind"] == "play" else "book-open")
            for it in lib["history"]])]
    if not (lib["recent_played"] or lib["recent_read"] or lib["history"]):
        blocks.append(card([note("Nothing yet. Surahs you read or listen to show up here.")]))
    return page_root(c, "history", blocks)


def note_editor(c):
    s, a = c.note_target
    data = c.text.get(s)
    blocks = [header(f"Note · {surah_name(c, s)} {s}:{a}", "Saved on this computer only", back=True)]
    if data and len(data["ayahs"]) >= a:
        blocks.append(card([arabic(data["ayahs"][a - 1], ARABIC_SIZES[c.store.settings["arabic_size"]])]))
    blocks.append(fenn.text_input("note:text", c.note_draft, hint="Write a note and press Enter to save",
                                  width=440, live=True))
    blocks.append(line([fenn.button("note:save", "Save note", icon="check", primary=True)],
                       fenn.button("note:delete", "Delete note", icon="trash")
                       if c.store.note(s, a) else None))
    return page_root(c, "note", blocks)


# Settings --------------------------------------------------------------------------------

def settings(c):
    st = c.store.settings
    used = c.cache.size() / (1024 * 1024)
    tr_names = ", ".join(c.edition_name(e) for e in st["translations"]) or "None"
    blocks = [header("Settings", "Display, listening and storage", back=True)]
    fonts = c.font_choices()
    labels = [f[0] for f in fonts]
    cur = next((i for i, f in enumerate(fonts) if f[1] == c.font_face()), len(fonts) - 1)
    sample = c.basmala_text
    blocks.append(card([
        section("Reading", "book-open-text"),
        caption("Arabic font", "text", True), fenn.chips("set:arabic_font", labels, cur),
        arabic(sample, ARABIC_SIZES[st["arabic_size"]], None, width=ARABIC_W) if sample else None,
        caption("Arabic text size", "text", True), fenn.chips("set:arabic_size", ARABIC_SIZE_LABELS, st["arabic_size"]),
        caption("Spacing", "text", True), fenn.chips("set:spacing", SPACINGS, st["spacing"]),
        line([fenn.column([fenn.text("Follow the recitation"),
                           caption("Moves the page to the ayah being recited")], gap=0)],
             fenn.toggle("set:follow", st["follow"])),
        line([fenn.column([fenn.text("Translations"), caption(tr_names if st["show_translation"] else "Hidden")], gap=0)],
             fenn.button("nav:translations", "Choose", icon="translate")),
    ]))
    blocks.append(card([
        section("Listening", "headphones"),
        line([fenn.column([fenn.text("Reciter"), caption(reciter_name(c, st["reciter"]))], gap=0)],
             fenn.button("nav:reciters", "Change", icon="microphone-stage")),
        caption("Speed", "text", True), fenn.chips("set:speed", SPEED_LABELS, st["speed"]),
        line([fenn.column([fenn.text("Play continuously"), caption("Next ayah starts by itself")], gap=0)],
             fenn.toggle("set:continuous", st["continuous"])),
        line([fenn.column([fenn.text("Continue to the next surah"), caption("When a surah ends")], gap=0)],
             fenn.toggle("set:auto_next_surah", st["auto_next_surah"])),
        line([fenn.column([fenn.text("Recite Bismillah first"),
                           caption("Before every surah except At-Tawbah")], gap=0)],
             fenn.toggle("set:basmala_audio", st["basmala_audio"])),
        line([fenn.column([fenn.text("Show on the notch while playing"),
                           caption("A ring and the ayah (2:255) in Fenn's top pill")], gap=0)],
             fenn.toggle("set:notch", st["notch"])),
        line([fenn.column([fenn.text("Show on Fenn's taskbar"),
                           caption("What's playing, with controls on click")], gap=0)],
             fenn.toggle("set:taskbar", st["taskbar"])),
    ]))
    blocks.append(card([
        section("Storage", "hard-drives"),
        line([fenn.column([fenn.text("Cache text and lists"),
                           caption(f"{used:.1f} MB of {api.DEFAULT_CACHE_MB} MB used · audio is never stored")], gap=0)],
             fenn.toggle("set:cache", st["cache"])),
        line([fenn.button("cache:clear", "Clear cache", icon="broom")],
             fenn.button("data:open", "Open data folder", icon="folder-open")),
    ]))
    blocks.append(card([
        section("Shortcuts and sources", "info"),
        note("Space play/pause · Right/Left next/previous ayah · B bookmark · Esc back · "
             "Ctrl+Alt+U opens Quran from anywhere."),
        note("Text: Tanzil Uthmani (tanzil.net, CC BY 3.0, unchanged) via AlQuran Cloud, with Quran.com "
             "as a fallback. Translations: Tanzil.net. Audio: Islamic Network CDN and Quran.com, "
             "streamed for listening only.", "faint"),
    ]))
    return page_root(c, "settings", blocks)
