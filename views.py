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

import math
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
INK = {"text": "#EDEDED", "dim": "#A3A3A3", "faint": "#7A7A7A", "accent": "#7C5CFF", "well": "#FFFFFF14"}
ARABIC_W = 520             # points: the Arabic image width inside an ayah card


def configure(renderer, dark, accent):
    global FONT
    FONT = renderer
    INK["text"] = "#EDEDED" if dark else "#1B1B1B"
    INK["dim"] = "#A3A3A3" if dark else "#5E5E5E"
    INK["faint"] = "#7A7A7A" if dark else "#8A8A8A"
    INK["well"] = "#FFFFFF14" if dark else "#00000012"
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


def _paragraph(value, color):
    # note() treats any Arabic as right-to-left, which would flip an English footnote that quotes it.
    letters = [ch for ch in value if ch.isalpha()]
    if 2 * sum(api.is_arabic(ch) for ch in letters) < len(letters):
        return fenn.text(value, size="small", color=color, wrap=True)
    return note(value, color)


def translation_nodes(value, color):
    """One ayah's translation; QuranEnc ones may come as [text, footnotes]."""
    text, footnotes = value if isinstance(value, list) else (value, "")
    return ([_paragraph(p, color) for p in text.splitlines() if p.strip()]
            + [_paragraph(p, "faint") for p in footnotes.splitlines() if p.strip()])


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
    return fenn.canvas(28, [fenn.circle(14, 14, 14, fill=INK["well"]),
                            fenn.glyph(14, 14, "star", size=18, color="yellow" if fav else "dim",
                                       fill=True if fav else None)],
                       width=28, id=f"fav:{s}",
                       tooltip="Favourite · click to remove" if fav else "Add to favourites")


AUTHOR = "Dhaanis Ali"
CREDIT = f"Made by {AUTHOR}"
REVIEW = "Enjoying it? Please leave a review in Fenn's Plugins tab. It helps others find it."

GOLD, GREEN, BLUE, ROSE, ORANGE, GREY = "#E3B341", "#3FB950", "#4EA8FF", "#E06C9F", "#F0883E", "#8B95A7"
TEAL, VIOLET = "#2DBBA6", "#9D7CFF"
SECTION_COLOURS = {"star": GOLD, "bookmark-simple": GOLD, "lightning": ORANGE, "list-bullets": BLUE,
                   "headphones": GREEN, "microphone-stage": GREEN, "translate": BLUE, "book-open-text": None,
                   "clock-counter-clockwise": VIOLET, "magnifying-glass": BLUE, "hard-drives": TEAL, "info": VIOLET, "heart": ROSE}


def _tint(colour):
    return INK["accent"] if colour in (None, "accent") else colour


def badge(icon, colour=None, size=30, fill=True):
    """An icon on a soft tinted circle (a canvas, so the tint can be any colour)."""
    col = _tint(colour)
    r = size / 2
    return fenn.canvas(size, [fenn.circle(r, r, r, fill=col + "2E"),
                              fenn.glyph(r, r, icon, size=int(size * 0.54), color=col, fill=True if fill else None)],
                       width=size)


def ayah_badge(a, active=False, sajda=False):
    """The ayah number in a ring: filled with the accent while it is being recited."""
    col = INK["accent"]
    shapes = [fenn.circle(15, 15, 14, fill=col if active else col + "24", stroke=None if active else col + "80", width=1.2),
              fenn.label(15, 15, str(a), size=11 if a < 100 else 9, color="#FFFFFF" if active else col,
                         anchor="center", bold=True)]
    if sajda:
        shapes.append(fenn.circle(26, 4, 3.5, fill=ORANGE))
    return fenn.canvas(30, shapes, width=30)


def empty(icon, title, sub, action=None, colour=None):
    kids = [fenn.spacer(4), badge(icon, colour or SECTION_COLOURS.get(icon), 44), fenn.text(title, bold=True), caption(sub)]
    if action is not None:
        kids.append(action)
    kids.append(fenn.spacer(4))
    return card([fenn.column(kids, gap=6, align="center")], padding=14)


def setting(title, sub, control, icon=None, colour=None):
    """A settings row: a small coloured icon, the words, and the control on the right."""
    left = [badge(icon, colour, 26)] if icon else []
    left.append(fenn.column([fenn.text(title)] + ([caption(sub)] if sub else []), gap=0))
    return line(left, control, gap=10)


def header(title, subtitle=None, icon="book-open-text", back=False, right=None):
    words = [fenn.text(title, size="title", bold=True)]
    if subtitle:
        words.append(caption(subtitle))
    left = []
    if back:
        left.append(fenn.button("nav:back", icon="caret-left", tooltip="Back"))
    left.append(badge(icon, None, 34))
    left.append(fenn.column(words, gap=0))
    return line(left, right, gap=10)


def section(title, icon=None, right=None, count=None, colour=None):
    parts = [badge(icon, colour or SECTION_COLOURS.get(icon), 24)] if icon else []
    parts.append(fenn.text(title, bold=True))
    if count is not None:
        parts.append(caption(str(count), "faint"))
    return line(parts, right, gap=8)


def banner(icon, title, detail="", color="orange", action=None):
    tint = {"orange": ORANGE, "red": "#F85149", "yellow": GOLD}.get(color, ORANGE)
    body = [line([badge(icon, tint, 28), fenn.text(title, bold=True)], gap=10),
            note(detail or "")]
    if action is not None:
        body.append(line([action]))
    return card(body)


def loading(label="Loading…"):
    return card([line([badge("circle-notch", None, 28, fill=False), fenn.text(label, color="dim")], gap=10)])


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


def ring_button(c, size=44):
    """Play/Pause inside a ring that fills as the current ayah plays. A clickable canvas
    (id "plring:<action>"), so the ring and the button are one control."""
    p = c.player
    col = INK["accent"]
    r = size / 2
    frac = min(1.0, max(0.0, p["pos"] / p["len"])) if p["len"] else 0
    playing = p["state"] in ("playing", "loading")
    if p["state"] == "error":
        icon, action, tip, col = "arrow-clockwise", "retry", "Retry", ORANGE
    elif p["state"] == "loading" or p.get("buffering"):
        icon, action, tip = "circle-notch", "toggle", "Loading… click to pause"
    else:
        icon, action, tip = ("pause", "toggle", "Pause (Space)") if playing else ("play", "toggle", "Play (Space)")
    ring = progress_ring(frac, icon, size, col)
    ring.update(id=f"plring:{action}", tooltip=tip)
    return ring


def progress_ring(frac, icon, size=44, colour=None):
    """A ring filled to `frac` with an icon in the middle (not clickable)."""
    col = _tint(colour)
    r = size / 2
    shapes = [fenn.circle(r, r, r - 1, fill=col + "26"), fenn.circle(r, r, r - 3, stroke=col + "40", width=3)]
    if frac > 0:
        end = max(6, round(360 * min(1.0, frac)))
        shapes.append(fenn.arc(r, r, r - 3, 0, end, color=col, width=3))
        t = math.radians(end)                                   # a small knob where the arc ends
        shapes.append(fenn.circle(round(r + (r - 3) * math.sin(t), 1), round(r - (r - 3) * math.cos(t), 1), 3.2,
                                  fill=col))
    shapes.append(fenn.glyph(r, r, icon, size=int(size * 0.42), color=col, fill=True))
    return fenn.canvas(size, shapes, width=size)


def ref_chip(text, colour=None):
    """A short reference such as 25:65 on a tinted pill."""
    col = _tint(colour)
    w = 14 + 7 * len(text)
    return fenn.canvas(22, [fenn.rect(0, 0, w, 22, fill=col + "2E", radius=11),
                            fenn.label(w / 2, 11, text, size=11, color=col, anchor="center", bold=True)], width=w)


def player_controls(c, open_id, open_label, open_icon, open_tip):
    """Time bar, then Previous / Play-Pause / Next as the main row, with Stop and an
    Open button smaller underneath. Used by listening mode and the taskbar popup."""
    p = c.player
    playing = p["state"] in ("playing", "loading")
    if p["state"] == "error":
        main = fenn.button("pl:retry", "Retry", icon="arrow-clockwise", primary=True, width=0, tooltip="Retry")
    else:
        main = fenn.button("pl:toggle", "Pause" if playing else "Play", icon="pause" if playing else "play",
                           primary=True, width=0, tooltip="Pause (Space)" if playing else "Play (Space)")
    frac = min(1.0, p["pos"] / p["len"]) if p["len"] else 0
    state = ("Loading…" if p["state"] == "loading" or p.get("buffering") else
             "Paused" if p["state"] == "paused" else "Stopped" if p["state"] == "error" else "Playing")
    return fenn.column([
        fenn.progress(frac, color="accent"),
        line([caption(mmss(p["pos"]) if p["len"] else state, "dim")],
             caption(mmss(p["len"]) if p["len"] else "", "dim")),
        fenn.grid(3, [fenn.button("pl:prev", icon="skip-back", width=0, tooltip="Previous ayah (Left)"),
                      main,
                      fenn.button("pl:next", icon="skip-forward", width=0, tooltip="Next ayah (Right)")], gap=8),
        line([fenn.button("pl:stop", "Stop", icon="stop", tooltip="Stop and release audio")],
             fenn.button(open_id, open_label, icon=open_icon, tooltip=open_tip)),
    ], gap=8)


def mini_player(c):
    p = c.player
    if not p["s"]:
        return None
    meta = c.surah(p["s"])
    where = "Bismillah" if p.get("basmala") else f"Ayah {p['a']}" + (f" of {meta['ayahs']}" if meta else "")
    state = "Loading…" if p.get("buffering") else {"paused": "Paused", "loading": "Loading…",
                                                    "idle": "Stopped"}.get(p["state"])
    who = c.reciter(p["reciter"])
    bits = [state, where, who["name"] if who else None, c.sleep_label() or None]
    if p.get("range_on") and p.get("range"):
        bits.append(f"Loop {p['range'][0]}–{p['range'][1]}")
    detail = " · ".join(b for b in bits if b)
    if p["state"] == "error":
        detail = p.get("error") or "Playback stopped"
    row = line([ring_button(c, 44),
                fenn.column([fenn.text(surah_name(c, p["s"]), bold=True, wrap=False),
                             caption(detail, "orange" if p["state"] == "error" else "dim")], gap=1)],
               [ref_chip("Bismillah" if p.get("basmala") else f"{p['s']}:{p['a']}"),
                arabic_name(meta["ar"], "body", "accent") if meta else None,
                fenn.button("pl:prev", icon="skip-back", tooltip="Previous ayah"),
                fenn.button("pl:next", icon="skip-forward", tooltip="Next ayah"),
                fenn.button("nav:listen", icon="headphones", tooltip="Listening mode")], gap=10)
    return card([row], gap=0, padding=8)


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
                     icon="moon-stars" if s["place"] == "Meccan" else "mosque",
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
    starts = []
    if c.player["s"]:
        # Something is playing: read along from the ayah being recited.
        s, a = c.player["s"], max(1, c.player["a"] or 1)
        starts.append(("book-open-text", None, "Read along", f"{surah_name(c, s)} · Ayah {a} · playing now",
                       fenn.button(f"go:{s}:{a}", "Read", icon="book-open", primary=True, width=0)))
    elif lib["last_read"]:
        s, a = lib["last_read"]
        starts.append(("book-open-text", None, "Continue reading", f"{surah_name(c, s)} · Ayah {a}",
                       fenn.button(f"go:{s}:{a}", "Read", icon="book-open", primary=True, width=0)))
    if ses and not c.player["s"]:
        starts.append(("headphones", GREEN, "Resume listening", f"{surah_name(c, ses['s'])} · Ayah {ses['a']}",
                       fenn.button("resume", "Play", icon="play", primary=not starts, width=0)))
    if len(starts) == 2:
        blocks.append(fenn.grid(2, [card([line([badge(i, col, 34)]), fenn.column([fenn.text(t, bold=True), caption(d)], gap=0),
                                          b], gap=8, padding=12)
                                    for i, col, t, d, b in starts], gap=8))
    elif starts:
        i, col, t, d, b = starts[0]
        blocks.append(card([line([badge(i, col, 38), fenn.column([fenn.text(t, bold=True), caption(d)], gap=0)], gap=12),
                            b], gap=10, padding=12))
    blocks.append(section("Quick open", "lightning"))
    blocks.append(fenn.grid(3, [fenn.button(f"s:{n}", surah_name(c, n), icon="book-open", width=0, tooltip=f"Surah {n}")
                                for n in QUICK_SURAHS], gap=6))
    if lib["fav_surahs"]:
        blocks.append(section("Favourites", "star", count=len(lib["fav_surahs"])))
        blocks.append(fenn.list_view([_surah_item(c.surahs[n - 1], prefix="s") for n in lib["fav_surahs"]]))
    blocks.append(section("All surahs", "list-bullets", count=len(c.surahs)))
    blocks.append(fenn.list_view([_surah_item(s, selected=(s["n"] == c.reader["s"])) for s in c.surahs]))
    blocks.append(note(f"{CREDIT} · {REVIEW}", "faint"))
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
    sajda = a in c.text_meta(s).get("sajda", [])
    left = [ayah_badge(a, active, sajda), caption(f"{s}:{a}", "accent" if active else "faint", True)]
    if active:
        left.append(fenn.icon("speaker-high", size=14, color="accent", fill=True))
    if bm:
        left.append(fenn.icon("bookmark-simple", size=14, color="yellow", fill=True))
    if sajda:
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
        kids += translation_nodes(value, "text" if active else "dim")
    if note_text:
        kids.append(note("Note: " + note_text, "yellow"))
    return card(kids, gap=inner, padding=pad)


def surah_hero(c, s, meta, fav, surah_playing):
    """The surah's header card: back, the names (English, then Arabic in the reading font),
    meaning, place and length, the favourite star and a Play button."""
    title = f"{s}. {meta['en']}" if meta else f"Surah {s}"
    words = [fenn.text(title, size="title", bold=True)]
    if meta:
        words.append(caption(f"{meta['meaning']} · {meta['ayahs']} ayahs · {meta['place']}"))
    top = line([fenn.button("nav:back", icon="caret-left", tooltip="Back"),
                badge("moon-stars" if meta and meta["place"] == "Meccan" else "mosque", GOLD, 36),
                fenn.column(words, gap=0)],
               [arabic_name(meta["ar"], "title", "accent") if meta else None], gap=10)
    play = fenn.button("pl:surah" if not surah_playing else "pl:toggle",
                       "Pause" if surah_playing else "Play surah",
                       icon="pause" if surah_playing else "play", primary=True,
                       tooltip="Pause" if surah_playing else "Listen to the whole surah")
    return card([top, line([fav_star(s, fav), caption("Favourite" if fav else "Add to favourites")], play)],
                gap=10, padding=12)


def _reader_footer(c, s, start, end, total):
    """The end of a page: how far through the surah, even Previous/Next buttons, then the sources."""
    kids = []
    if end >= total:
        kids.append(line([badge("check-circle", GREEN, 30),
                          fenn.column([fenn.text(f"End of {surah_name(c, s)}", bold=True),
                                       caption(f"All {total} ayahs")], gap=0)], gap=10))
    else:
        kids.append(line([badge("book-open", BLUE, 30),
                          fenn.column([fenn.text(f"Ayahs {start}–{end}", bold=True),
                                       caption(f"of {total} · {total - end} more")], gap=0)],
                         [caption(f"{round(end * 100 / total)}%", color="accent", bold=True)], gap=10))
    kids.append(fenn.progress(end / total, color="accent"))
    nav = []
    if start > 1:
        nav.append(fenn.button("page:prev", "Previous", icon="caret-left", width=0, tooltip="Previous ayahs"))
    elif s > 1 and end >= total:
        nav.append(fenn.button(f"s:{s - 1}", surah_name(c, s - 1), icon="arrow-left", width=0,
                               tooltip="Previous surah"))
    if end < total:
        nav.append(fenn.button("page:next", "Next ayahs", icon="caret-right", primary=True, width=0,
                               tooltip=f"Ayahs {end + 1}–{min(total, end + PAGE_SIZE)}"))
    elif s < 114:
        nav.append(fenn.button(f"s:{s + 1}", f"Next: {surah_name(c, s + 1)}", icon="arrow-right",
                               primary=True, width=0, tooltip=f"Surah {s + 1}"))
    if nav:
        kids.append(fenn.grid(len(nav), nav, gap=8))
    return fenn.column([card(kids, gap=10, padding=12),
                        note(c.attribution(s), "faint")], gap=8)


def reader(c):
    s = c.reader["s"]
    meta = c.surah(s)
    fav = s in c.store.library["fav_surahs"]
    p = c.player
    surah_playing = p["s"] == s and p["state"] in ("playing", "loading")
    blocks = [surah_hero(c, s, meta, fav, surah_playing)]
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
                           [fenn.text_input(f"jump:{c.jump_gen}", "", hint="Go to ayah", width=96),
                            fenn.button("page:prev", icon="caret-left", tooltip="Previous ayahs"),
                            fenn.button("page:next", icon="caret-right", tooltip="Next ayahs")], gap=6))
    if start == 1 and data.get("basmala") and c.basmala_text:
        active = p["s"] == s and p.get("basmala")
        blocks.append(arabic(c.basmala_text, ARABIC_SIZES[st["arabic_size"]],
                             "accent" if active else "dim", align="center"))
    trs = c.active_translations(s) if st["show_translation"] else []
    if st["show_translation"]:
        blocks += [note(credit, "faint") for credit in c.quranenc_credits(s)]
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
    blocks.append(_reader_footer(c, s, start, end, total))
    return page_root(c, f"read:{s}:{start}", blocks, keys=True)


# Listening mode ---------------------------------------------------------------------------

def _listen_player(c):
    """The player at the top of listening mode: where it is, then the controls."""
    p = c.player
    s, a = p["s"], p["a"]
    total = c.ayah_count(s) or 0
    where = "Bismillah" if p.get("basmala") else f"Ayah {a}" + (f" of {total}" if total else "")
    kids = [line([progress_ring(surah_progress(c), "speaker-high" if p["state"] == "playing" else "pause"
                                if p["state"] == "paused" else "circle-notch" if p["state"] == "loading" else "warning",
                                40, ORANGE if p["state"] == "error" else None),
                  fenn.column([fenn.text(where, bold=True),
                               caption(f"{round(surah_progress(c) * 100)}% of the surah")], gap=0)], gap=10),
            player_controls(c, f"go:{s}:{a}", "Read", "book-open", "Open in reading mode")]
    if p["state"] == "error":
        kids.append(note(p.get("error") or "Playback stopped.", "orange"))
    return card(kids, gap=10, padding=12)


def surah_progress(c):
    """How far through the surah the recited ayah is, 0..1."""
    p = c.player
    total = c.ayah_count(p["s"]) or 1
    return round(min(1.0, max(0.0, (p["a"] - (1 if p.get("basmala") else 0)) / total)), 3)


def listen(c):
    p = c.player
    st = c.store.settings
    blocks = []
    if not p["s"]:
        blocks.append(header("Listening", "Nothing playing yet", icon="headphones", back=True))
        blocks.append(empty("headphones", "Nothing playing", "Open a surah and press Play, or resume from Home."))
        return page_root(c, "listen", blocks)
    s, a = p["s"], p["a"]
    meta = c.surah(s)
    blocks.append(header(f"{s}. {meta['en']}" if meta else f"Surah {s}",
                         reciter_name(c, p["reciter"]), icon="headphones", back=True,
                         right=[arabic_name(meta["ar"], "title") if meta else None]))
    blocks.append(_listen_player(c))
    data = c.text.get(s)
    size = ARABIC_SIZES[min(len(ARABIC_SIZES) - 1, st["arabic_size"] + 1)]
    if data:
        trs = c.active_translations(s) if st["show_translation"] else []
        if p.get("basmala") and c.basmala_text:
            blocks.append(card([line([badge("sparkle", GOLD, 28), caption("Bismillah", "accent", True)]),
                                arabic(c.basmala_text, size, "accent", align="center")]))
        else:
            kids = [line([ayah_badge(a, True), caption(f"{s}:{a}", "accent", True),
                          fenn.icon("speaker-high", size=14, color="accent", fill=True)],
                         fenn.button(f"bm:{s}:{a}", icon="bookmark-simple",
                                     tooltip="Remove bookmark" if c.store.is_bookmarked(s, a) else "Bookmark")),
                    arabic(data["ayahs"][a - 1], size, "accent")]
            for t in trs:
                if t and len(t) >= a:
                    kids += translation_nodes(t[a - 1], "text")
            if st["show_translation"]:
                kids += [note(credit, "faint") for credit in c.quranenc_credits(s)]
            blocks.append(card(kids, padding=14))
        nxt = [n for n in range(a + (0 if p.get("basmala") else 1), min(len(data["ayahs"]), a + 2) + 1)]
        for n in nxt:
            blocks.append(card([line([ayah_badge(n), caption(f"{s}:{n} · next", "faint")]),
                                arabic(data["ayahs"][n - 1], ARABIC_SIZES[st["arabic_size"]], "dim")],
                               padding=10, gap=4))
    elif c.errors.get(f"text:{s}"):
        blocks.append(banner("wifi-slash", "Couldn't load the text", c.errors[f"text:{s}"],
                             action=fenn.button(f"retry:text:{s}", "Retry", icon="arrow-clockwise")))
    else:
        blocks.append(loading())

    blocks.append(card([
        setting("Repeat each ayah", None, None, "repeat-once", GREEN), fenn.chips("set:repeat", REPEAT_LABELS, st["repeat"]),
        setting("Speed", None, None, "gauge", GREEN), fenn.chips("set:speed", SPEED_LABELS, st["speed"]),
    ]))
    blocks.append(line([fenn.button("listen:more", "Fewer options" if c.listen_more else "More options",
                                    icon="caret-up" if c.listen_more else "caret-down")],
                       fenn.button("nav:reciters", "Change reciter", icon="microphone-stage")))
    if not c.listen_more:
        return page_root(c, "listen", blocks, keys=True, mini=False)
    blocks.append(card([
        setting("Volume", f"{round(st['volume'] * 100)}%", None, "speaker-high", BLUE),
        fenn.slider("set:volume", round(st["volume"], 2), 0, 1, 0.05),
        setting("Sleep timer", c.sleep_label() or None, None, "moon", ROSE),
        fenn.chips("set:sleep", SLEEP_LABELS, c.sleep_index),
    ]))
    rng = p.get("range") or [a, a]
    total = meta["ayahs"] if meta else 286
    blocks.append(card([
        setting("Repeat a range", f"Loops ayahs {rng[0]}–{rng[1]} of this surah",
                fenn.toggle("range:on", bool(p.get("range_on"))), "arrows-clockwise", ORANGE),
        line([caption("From"), fenn.text_input("range:from", str(rng[0]), hint="1", width=70),
              caption("to"), fenn.text_input("range:to", str(rng[1]), hint=str(total), width=70)],
             caption("Press Enter to set")),
    ]))
    blocks.append(card([
        setting("Play continuously", "Moves on to the next ayah by itself",
                fenn.toggle("set:continuous", st["continuous"]), "repeat", GREEN),
        setting("Continue to the next surah", "At the end of a surah",
                fenn.toggle("set:auto_next_surah", st["auto_next_surah"]), "skip-forward", GREEN),
    ]))
    return page_root(c, "listen", blocks, keys=True, mini=False)   # one scroll position: the current ayah is always on top


# Reciters ----------------------------------------------------------------------------------

def reciters(c):
    st = c.store.settings
    blocks = [header("Reciters", "Streamed verse by verse, never downloaded in full", icon="microphone-stage", back=True)]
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
            line([badge("microphone-stage", GREEN, 38),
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
        blocks.append(empty("microphone-stage", "No matches", "No reciter matches that search."))
    blocks.append(note("Audio streams from AlQuran Cloud (cdn.islamic.network), Quran.com "
                       "(verses.quran.com, quranicaudio.com mirrors) and EveryAyah.com. "
                       "All 114 surahs, verse by verse.", "faint"))
    return page_root(c, "reciters", blocks)


def _reciter_detail(r):
    bits = [r.get("style") or ("Recitation" if r["kind"] == "recitation" else
                               "Translation · " + api.LANG_NAMES.get(r["lang"], r["lang"]))]
    if r["id"].startswith("aq:"):
        bits.append("Up to 128 kbps, with a 64 kbps fallback")
    elif r.get("bitrate"):
        bits.append(r["bitrate"].replace("kbps", " kbps"))
    bits.append(r["provider"])
    return " · ".join(bits)


# Translations ------------------------------------------------------------------------------

def translations(c):
    st = c.store.settings
    blocks = [header("Translations", "Pick up to 4 · shown under the Arabic", icon="translate", back=True),
              card([setting("Show translations", "Turn off for Arabic only",
                            fenn.toggle("set:show_translation", st["show_translation"]), "eye", BLUE)])]
    if c.errors.get("tr-editions"):
        blocks.append(banner("wifi-slash", "Couldn't load translations", c.errors["tr-editions"],
                             action=fenn.button("retry:tr-editions", "Retry", icon="arrow-clockwise")))
        return page_root(c, "translations", blocks)
    if c.tr_editions is None:
        blocks.append(loading("Loading translations…"))
        return page_root(c, "translations", blocks)
    for enc, source in ((False, "Tanzil.net, served by AlQuran Cloud"), (True, "QuranEnc.com")):
        mine = [e for e in c.tr_editions if e["id"].startswith("qe:") == enc]
        if mine:
            blocks.append(caption(f"From {source}", "accent", True))
        for code, lang in api.TRANSLATION_LANGS:
            eds = [e for e in mine if e["lang"] == code]
            if not eds:
                continue
            rows = [section(lang, "translate", count=len(eds))]
            for e in eds:
                sub = f"QuranEnc.com · version {e['version']}" if enc else e["id"]
                rows.append(line([fenn.column([fenn.text(e["name"]), caption(sub)], gap=0)],
                                 fenn.toggle(f"tr:{e['id']}", e["id"] in st["translations"])))
            blocks.append(card(rows))
    blocks.append(note("Each translation is shown exactly as published, with its translator's or publisher's "
                       "name. Search does not cover the QuranEnc ones.", "faint"))
    return page_root(c, "translations", blocks)


# Search ------------------------------------------------------------------------------------

def search(c):
    sr = c.search_state
    blocks = [header("Search", "Surah names, 2:255, Arabic words or translation words", icon="magnifying-glass", back=True),
              fenn.text_input("q", sr["q"], hint="Type, then press Enter to search the text", width=440, live=True)]
    q = sr["q"].strip()
    if not q:
        blocks.append(empty("magnifying-glass", "Search the Quran", "Try Yaseen · 36 · 2:255 · mercy · or any Arabic word"))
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
        blocks.append(section(f"Ayahs in {label}", "magnifying-glass", count=res["count"]))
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
            blocks.append(empty("magnifying-glass", "No ayahs found", "Try fewer or different words."))
    elif not ref and not names:
        blocks.append(note("Press Enter to search the Quran text"
                           + ("" if api.is_arabic(q) else f" in {c.edition_name(c.search_edition())}") + "."))
    return page_root(c, "search", blocks)


# Bookmarks, notes and history ---------------------------------------------------------------

def bookmarks(c):
    blocks = [header("Saved", "Bookmarks, notes and favourites", icon="bookmarks-simple", back=True,
                     right=fenn.button("nav:history", "History", icon="clock-counter-clockwise"))]
    bms = c.store.bookmarks()
    if not bms:
        blocks.append(empty("bookmark-simple", "No bookmarks yet",
                            "Tap the bookmark on any ayah to keep it here, with your notes."))
    else:
        items = []
        for s, a, text, _ in bms:
            items.append(fenn.item(f"go:{s}:{a}", f"{surah_name(c, s)} {s}:{a}",
                                   subtitle=("Note: " + text) if text else "Bookmarked ayah",
                                   icon="note" if text else "bookmark-simple"))
        blocks += [section("Bookmarks", "bookmark-simple", count=len(bms)), fenn.list_view(items)]
    fav = c.store.library["fav_surahs"]
    if fav and c.surahs:
        blocks += [section("Favourite surahs", "star", count=len(fav)),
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
    blocks = [header("History", "Recent reading and listening", icon="clock-counter-clockwise", back=True,
                     right=fenn.button("hist:clear", "Clear", icon="trash"))]
    if lib["recent_played"]:
        blocks += [section("Recently played", "headphones", count=len(lib["recent_played"])), fenn.list_view([
            fenn.item(f"playfrom:{it['s']}:{it['a']}", f"{surah_name(c, it['s'])} {it['s']}:{it['a']}",
                      subtitle=f"{reciter_name(c, it['reciter'])} · {_when(it['t'], now)}", icon="play")
            for it in lib["recent_played"]])]
    if lib["recent_read"]:
        blocks += [section("Recently read", "book-open-text", count=len(lib["recent_read"])), fenn.list_view([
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
        blocks.append(empty("clock-counter-clockwise", "Nothing yet", "Surahs you read or listen to show up here."))
    return page_root(c, "history", blocks)


def note_editor(c):
    s, a = c.note_target
    data = c.text.get(s)
    blocks = [header(f"Note · {surah_name(c, s)} {s}:{a}", "Saved on this computer only", icon="note-pencil", back=True)]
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
    blocks = [header("Settings", "Display, listening and storage", icon="gear-six", back=True)]
    fonts = c.font_choices()
    labels = [f[0] for f in fonts]
    cur = next((i for i, f in enumerate(fonts) if f[1] == c.font_face()), len(fonts) - 1)
    sample = c.basmala_text
    blocks.append(card([
        section("Reading", "book-open-text"),
        setting("Arabic font", "The script used for the Quran text", None, "text-aa", BLUE),
        fenn.chips("set:arabic_font", labels, cur),
        card([arabic(sample, ARABIC_SIZES[st["arabic_size"]], None, width=ARABIC_W - 30)], padding=10) if sample else None,
        setting("Arabic text size", None, None, "text-t", BLUE),
        fenn.chips("set:arabic_size", ARABIC_SIZE_LABELS, st["arabic_size"]),
        setting("Spacing", None, None, "arrows-out-line-vertical", BLUE),
        fenn.chips("set:spacing", SPACINGS, st["spacing"]),
        fenn.divider(),
        setting("Follow the recitation", "Moves the page to the ayah being recited",
                fenn.toggle("set:follow", st["follow"]), "arrows-down-up", None),
        setting("Translations", tr_names if st["show_translation"] else "Hidden",
                fenn.button("nav:translations", "Choose", icon="translate"), "translate", BLUE),
    ], gap=10))
    blocks.append(card([
        section("Listening", "headphones"),
        setting("Reciter", reciter_name(c, st["reciter"]),
                fenn.button("nav:reciters", "Change", icon="microphone-stage"), "microphone-stage", GREEN),
        setting("Speed", None, None, "gauge", GREEN),
        fenn.chips("set:speed", SPEED_LABELS, st["speed"]),
        fenn.divider(),
        setting("Play continuously", "Next ayah starts by itself",
                fenn.toggle("set:continuous", st["continuous"]), "repeat", GREEN),
        setting("Continue to the next surah", "When a surah ends",
                fenn.toggle("set:auto_next_surah", st["auto_next_surah"]), "skip-forward", GREEN),
        setting("Recite Bismillah first", "Before every surah except At-Tawbah",
                fenn.toggle("set:basmala_audio", st["basmala_audio"]), "sparkle", GOLD),
        setting("Show on the notch while playing", "A ring and the ayah (2:255) in Fenn's top pill",
                fenn.toggle("set:notch", st["notch"]), "circle-half", ROSE),
        setting("Show on Fenn's taskbar", "What's playing, with controls on click",
                fenn.toggle("set:taskbar", st["taskbar"]), "squares-four", ROSE),
    ], gap=10))
    blocks.append(card([
        section("Storage", "hard-drives"),
        setting("Cache text and lists", f"{used:.1f} MB of {api.DEFAULT_CACHE_MB} MB used · audio is never stored",
                fenn.toggle("set:cache", st["cache"]), "database", TEAL),
        fenn.grid(2, [fenn.button("cache:clear", "Clear cache", icon="broom", width=0),
                      fenn.button("data:open", "Open data folder", icon="folder-open", width=0)], gap=6),
    ], gap=10))
    blocks.append(card([
        section("About", "heart"),
        setting("Quran for Fenn", CREDIT, None, "book-open-text", ROSE),
        setting("Enjoying it?", "Please leave a review in Fenn's Plugins tab. It helps others find it.",
                None, "star", GOLD),
    ], gap=10))
    blocks.append(card([
        section("Shortcuts and sources", "info"),
        setting("Keyboard", "Space play/pause · Left/Right previous/next ayah · B bookmark · Esc back", None,
                "keyboard", VIOLET),
        setting("Open from anywhere", "Ctrl+Alt+U", None, "command", VIOLET),
        note("Text: Tanzil Uthmani (tanzil.net, CC BY 3.0, unchanged) via AlQuran Cloud, with Quran.com "
             "as a fallback. Translations: Tanzil.net and QuranEnc.com. Audio: Islamic Network CDN, Quran.com and EveryAyah.com, "
             "streamed for listening only.", "faint"),
    ], gap=10))
    return page_root(c, "settings", blocks)
