"""Quran on Fenn's taskbar and in the notch pill.

Fenn draws these itself from JSON messages, like the tile and the page. The
taskbar ones need the [taskbar] table in plugin.toml:

    {"type": "bar", "segments": [...], "tooltip": ..., "menu": [...]}
    {"type": "preview", "view": ...}                  shows on hover
    {"type": "popup", "view": ..., "title": ...}      opens on a click
    {"type": "badge", "badge": {...} | None}          the ring in the notch pill
    {"type": "active", "active": bool}                asks Fenn to show this plugin's badge

Fenn reports "taskbar" (on/off), "popup_open"/"popup_close" and
"preview_open"/"preview_close". Menu picks and popup buttons arrive as normal
"event" messages, so they reuse the player's ids (pl:toggle, pl:prev, ...).
"""

import fenn
import views

POPUP_WIDTH = 360            # keep in step with plugin.toml [taskbar]
ARABIC_IN_POPUP = 318        # the popup's inner width, for the current ayah's image


def _segment(text, icon=None, sub=None, color=None, ring=None, dim=None):
    seg = {"text": str(text), "icon": icon, "sub": sub, "color": color, "ring": ring, "dim": dim}
    return {k: v for k, v in seg.items() if v is not None}


def _live(c):
    p = c.player
    return bool(p["s"]) and p["state"] in ("playing", "loading", "paused", "error")


def surah_progress(c):
    """How far through the surah the recited ayah is, 0..1."""
    p = c.player
    total = c.ayah_count(p["s"]) or 1
    return round(min(1.0, max(0.0, (p["a"] - (1 if p.get("basmala") else 0)) / total)), 3)


def _state_word(c):
    p = c.player
    if p["state"] == "error":
        return "Stopped"
    if p["state"] == "loading" or p.get("buffering"):
        return "Loading"
    return "Paused" if p["state"] == "paused" else "Playing"


# The notch pill ---------------------------------------------------------------------

def badge(c):
    """A ring through the surah with the ayah reference while reciting; nothing otherwise,
    so other plugins' badges (such as the next prayer) come back."""
    if not c.store.settings["notch"] or not _live(c):
        return None
    p = c.player
    label = "Bismillah" if p.get("basmala") else f"{p['s']}:{p['a']}"
    return {"kind": "ring", "progress": surah_progress(c), "label": label}


# The taskbar item --------------------------------------------------------------------

def menu(c):
    p = c.player
    items = []
    if _live(c):
        playing = p["state"] in ("playing", "loading")
        items += [{"id": "pl:toggle", "label": "Pause" if playing else "Play", "icon": "pause" if playing else "play"},
                  {"id": "pl:next", "label": "Next ayah", "icon": "skip-forward"},
                  {"id": "pl:prev", "label": "Previous ayah", "icon": "skip-back"},
                  {"id": "pl:stop", "label": "Stop", "icon": "stop"}]
    elif c.store.library["session"]:
        items.append({"id": "resume", "label": "Resume listening", "icon": "play"})
    items += [{"id": "bar:open", "label": "Open Quran", "icon": "book-open-text"},
              {"id": "bar:hide", "label": "Hide from taskbar", "icon": "x-circle"}]
    return items


def bar(c):
    p = c.player
    if _live(c):
        name = views.surah_name(c, p["s"])
        ref = "Bismillah" if p.get("basmala") else f"{p['s']}:{p['a']}"
        state = _state_word(c)
        seg = _segment(ref, icon="book-open-text", sub=name if state == "Playing" else f"{state} · {name}",
                       color="orange" if p["state"] == "error" else "accent",
                       ring=surah_progress(c), dim=True if p["state"] == "paused" else None)
        who = _reciter(c, p["reciter"])
        tip = f"{name} {ref} · {state}" + (f" · {who}" if who else "") + " · Click for controls"
    else:
        last = c.store.library["last_read"]
        seg = _segment("", icon="book-open-text", color="accent")
        tip = (f"Quran · Continue at {views.surah_name(c, last[0])} {last[0]}:{last[1]}" if last
               else "Quran · Read and listen") + " · Click to open"
    return {"type": "bar", "segments": [seg], "tooltip": tip, "menu": menu(c)}


def _controls(c):
    """Stop, Previous, Play-Pause, Next, Open as five equal full-width buttons.

    Fenn's rows can't centre a group (all free space goes to the first spacer, and a
    centring column still stretches the row), so an even grid keeps it balanced."""
    p = c.player
    playing = p["state"] in ("playing", "loading")
    if p["state"] == "error":
        main = fenn.button("pl:retry", icon="arrow-clockwise", primary=True, width=0, tooltip="Retry")
    else:
        main = fenn.button("pl:toggle", icon="pause" if playing else "play", primary=True, width=0,
                           tooltip="Pause" if playing else "Play")
    return fenn.grid(5, [fenn.button("pl:stop", icon="stop", width=0, tooltip="Stop"),
                         fenn.button("pl:prev", icon="skip-back", width=0, tooltip="Previous ayah"),
                         main,
                         fenn.button("pl:next", icon="skip-forward", width=0, tooltip="Next ayah"),
                         fenn.button("bar:open", icon="arrow-square-out", width=0, tooltip="Open Quran")],
                     gap=6)


def _reciter(c, rid):
    """The reciter's short name, or None while the list hasn't loaded (no placeholder)."""
    r = c.reciter(rid)
    return r["name"] if r else None


def preview(c):
    """The hover card. Seen on screen in Fenn 0.7.0: a row placed straight in the preview's
    root column is drawn taller than Fenn measures it, which cut off the card's bottom row.
    So the rows sit one column in."""
    return fenn.column([_preview(c), fenn.spacer(size=40)])    # Fenn still measures it ~30 px short


def _preview(c):
    """Shown on hover: what's playing at a glance, or where you left off."""
    p = c.player
    if not _live(c):
        last = c.store.library["last_read"]
        ses = c.store.library["session"]
        detail = (f"Continue at {views.surah_name(c, last[0])} {last[0]}:{last[1]}" if last else
                  f"Resume {views.surah_name(c, ses['s'])} {ses['s']}:{ses['a']}" if ses else
                  "Read and listen to the Quran")
        return fenn.column([
            views.line([fenn.icon("book-open-text", size=22, color="accent", fill=True),
                        fenn.column([fenn.text("Quran", bold=True), views.caption(detail)], gap=0)], gap=10),
            views.caption("Click for options · Right-click for the menu"),
        ], gap=8)
    s = p["s"]
    meta = c.surah(s)
    total = c.ayah_count(s) or 0
    state = _state_word(c)
    icon = {"Playing": "speaker-high", "Paused": "pause", "Loading": "circle-notch"}.get(state, "warning")
    where = "Bismillah" if p.get("basmala") else f"Ayah {p['a']}" + (f" of {total}" if total else "")
    who = _reciter(c, p["reciter"])
    head = views.line([fenn.icon(icon, size=20, color="orange" if state == "Stopped" else "accent", fill=True),
                       fenn.column([fenn.text(views.surah_name(c, s), bold=True),
                                    views.caption(where + (f" · {who}" if who else ""))], gap=0)],
                      views.arabic_name(meta["ar"], "body") if meta else None, gap=10)
    frac = (p["pos"] / p["len"]) if p["len"] else 0
    return fenn.column([
        head,
        fenn.column([fenn.progress(min(1.0, frac), color="accent"),
                     views.line([views.caption(state)],
                                views.caption(f"{views.mmss(p['pos'])} / {views.mmss(p['len'])}" if p["len"]
                                              else f"{round(surah_progress(c) * 100)}% of the surah"))],
                    gap=4),    ], gap=8)


def _start_card(icon, title, detail, button):
    """A start option: accent icon, two lines of text, and its action on the right.

    Deliberately not in a card. Seen in Fenn 0.7.0: a row holding a button inside a
    card is drawn taller than Fenn measures it, and the taskbar popup is sized from
    that measure, so two such cards pushed "Open Quran" out of the popup.
    """
    return views.line([fenn.icon(icon, size=20, color="accent", fill=True),
                       fenn.column([fenn.text(title, bold=True), views.caption(detail)], gap=0)],
                      button, gap=10)


def _idle_popup(c):
    """Ways to start: continue reading, resume listening, or open the plugin."""
    lib = c.store.library
    rows = []
    if lib["last_read"]:
        s, a = lib["last_read"]
        rows.append(_start_card("book-open-text", "Continue reading", f"{views.surah_name(c, s)} · Ayah {a}",
                                fenn.button("bar:read", "Read", icon="book-open", primary=True)))
    if lib["session"]:
        ses = lib["session"]
        detail = f"{views.surah_name(c, ses['s'])} · Ayah {ses['a']}"
        if c.reciter(ses.get("reciter")):
            detail += f" · {c.reciter(ses['reciter'])['name']}"
        rows.append(_start_card("headphones", "Resume listening", detail,
                                fenn.button("resume", "Play", icon="play", primary=not lib["last_read"])))
    if not rows:
        rows.append(views.card([views.line([fenn.icon("book-open-text", size=20, color="accent", fill=True),
                                            fenn.column([fenn.text("Start reading", bold=True),
                                                         views.caption("Pick a surah to read or listen to.")],
                                                        gap=0)])], padding=10))
    kids = []
    for row in rows:                       # a thin line between options, instead of cards
        kids += [row, fenn.divider()]
    # A row with a normal-width button, like the reciting popup's last row: a full-width
    # button here is also measured a little short and its bottom edge got clipped.
    kids.append(views.line([views.caption("Surahs, search, bookmarks and settings")],
                           fenn.button("bar:open", "Open Quran", icon="arrow-square-out")))
    kids.append(fenn.spacer(size=6))       # Fenn's measure still comes up a few pixels short
    return fenn.column(kids, gap=10)


def popup(c):
    """(view, title): the current ayah with controls, or ways to start."""
    p = c.player
    if not _live(c):
        return fenn.column([_idle_popup(c)]), "Quran"     # one column in, as in preview()
    s, a = p["s"], p["a"]
    meta = c.surah(s)
    data = c.text.get(s)
    total = c.ayah_count(s) or 0
    where = "Bismillah" if p.get("basmala") else f"Ayah {a}" + (f" of {total}" if total else "")
    who = _reciter(c, p["reciter"])
    state = _state_word(c)
    icon = {"Playing": "speaker-high", "Paused": "pause", "Loading": "circle-notch"}.get(state, "warning")
    kids = [views.line([views.progress_ring(surah_progress(c), icon, 42, views.ORANGE if state == "Stopped" else None),
                        fenn.column([fenn.text(f"{s}. {meta['en']}" if meta else f"Surah {s}", bold=True),
                                     views.caption(where + (f" · {who}" if who else ""))], gap=0)],
                       views.arabic_name(meta["ar"], "body", "accent") if meta else None, gap=10)]
    text = c.basmala_text if p.get("basmala") else (data["ayahs"][a - 1] if data and len(data["ayahs"]) >= a else None)
    if text:
        kids.append(views.card([views.arabic(text, "title", "accent", width=ARABIC_IN_POPUP - 24,
                                             align="center" if p.get("basmala") else "end")], padding=10))
    if p["state"] == "error":
        kids.append(views.note(p.get("error") or "Playback stopped.", "orange"))
    kids.append(views.player_controls(c, "bar:open", "Open", "arrow-square-out", "Open Quran"))
    return fenn.column([fenn.column(kids, gap=10)]), "Quran"     # nested too: Stop and Open were clipped
