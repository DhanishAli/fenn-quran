"""Draws Arabic text with a real Arabic font and hands Fenn a small PNG.

Fenn draws every text node in Segoe UI, which is hard to read for Quranic
script with its marks. Fenn can show images, so the Quran text is drawn here
with Windows' own text engine (GDI + Uniscribe, which shapes Arabic and wraps
right-to-left lines in the right order) in a font the user already has, such
as Amiri Quran. Nothing is bundled and nothing is written to disk.

The text is drawn white on black at 2x, the brightness becomes the alpha of a
single-colour PNG, and Fenn shows it at 1x so it stays sharp on scaled screens.
Pure standard library: ctypes, zlib, struct, base64.
"""

import base64
import ctypes
import struct
import zlib
from collections import OrderedDict
from ctypes import wintypes

SCALE = 2                    # drawn at 2x, shown at 1x

# (label, face name, size boost). The boost evens out how large each face looks:
# Amiri's letters are small for their point size, Segoe UI's are large.
FONTS = [
    ("Amiri Quran", "Amiri Quran", 1.30),
    ("Al Qalam", "Al Qalam Quran Majeed 2", 1.25),
    ("Amiri", "Amiri", 1.30),
    ("Majalla", "Sakkal Majalla", 1.35),
    ("Typesetting", "Arabic Typesetting", 1.55),
    ("Noto Naskh", "Noto Naskh Arabic", 1.10),
    ("Lateef", "Lateef", 1.45),
    ("Traditional", "Traditional Arabic", 1.25),
]

# Pixel heights (at 1x) for the reader's S / M / L / XL and the title size.
SIZES = {"small": 15, "body": 18, "title": 22, "big": 28, "huge": 36}

try:
    _gdi = ctypes.WinDLL("gdi32")
    _user = ctypes.WinDLL("user32")
except (OSError, AttributeError):          # not Windows: the plugin falls back to text nodes
    _gdi = _user = None

DT_CENTER, DT_RIGHT, DT_WORDBREAK, DT_CALCRECT = 0x1, 0x2, 0x10, 0x400
DT_NOPREFIX, DT_SINGLELINE, DT_RTLREADING = 0x800, 0x20, 0x20000
ANTIALIASED_QUALITY, ARABIC_CHARSET = 4, 178


class _BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
                ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD),
                ("biCompression", wintypes.DWORD), ("biSizeImage", wintypes.DWORD),
                ("biXPelsPerMeter", wintypes.LONG), ("biYPelsPerMeter", wintypes.LONG),
                ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD)]


if _gdi is not None:
    _gdi.CreateCompatibleDC.restype = wintypes.HDC
    _gdi.CreateCompatibleDC.argtypes = [wintypes.HDC]
    _gdi.CreateDIBSection.restype = wintypes.HBITMAP
    _gdi.CreateDIBSection.argtypes = [wintypes.HDC, ctypes.c_void_p, wintypes.UINT,
                                      ctypes.POINTER(ctypes.c_void_p), wintypes.HANDLE, wintypes.DWORD]
    _gdi.CreateFontW.restype = wintypes.HFONT
    _gdi.CreateFontW.argtypes = [ctypes.c_int] * 5 + [wintypes.DWORD] * 8 + [wintypes.LPCWSTR]
    _gdi.SelectObject.restype = wintypes.HGDIOBJ
    _gdi.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
    _gdi.DeleteObject.argtypes = [wintypes.HGDIOBJ]
    _gdi.DeleteDC.argtypes = [wintypes.HDC]
    _gdi.SetTextColor.argtypes = [wintypes.HDC, wintypes.DWORD]
    _gdi.SetBkMode.argtypes = [wintypes.HDC, ctypes.c_int]
    _gdi.GetTextFaceW.argtypes = [wintypes.HDC, ctypes.c_int, wintypes.LPWSTR]
    _user.DrawTextW.argtypes = [wintypes.HDC, wintypes.LPCWSTR, ctypes.c_int,
                                ctypes.POINTER(wintypes.RECT), wintypes.UINT]


def _font(face, px):
    return _gdi.CreateFontW(-int(px), 0, 0, 0, 400, 0, 0, 0, ARABIC_CHARSET, 0, 0,
                            ANTIALIASED_QUALITY, 0, face)


_installed = {}


def installed(face):
    """True when Windows really has this face (it substitutes another one silently)."""
    if _gdi is None:
        return False
    if face not in _installed:
        dc = _gdi.CreateCompatibleDC(None)
        f = _font(face, 20)
        old = _gdi.SelectObject(dc, f)
        buf = ctypes.create_unicode_buffer(64)
        _gdi.GetTextFaceW(dc, 64, buf)
        _gdi.SelectObject(dc, old)
        _gdi.DeleteObject(f)
        _gdi.DeleteDC(dc)
        _installed[face] = buf.value.lower() == face.lower()
    return _installed[face]


def available():
    """The fonts from FONTS that are installed, best first: [(label, face, boost)]."""
    return [f for f in FONTS if installed(f[1])]


def _png(w, h, rgb, alpha):
    """A colour-type-6 PNG of one colour with the given alpha bytes (row-major)."""
    r, g, b = rgb
    n = w * h
    px = bytearray(n * 4)
    px[0::4] = bytes((r,)) * n
    px[1::4] = bytes((g,)) * n
    px[2::4] = bytes((b,)) * n
    px[3::4] = alpha
    stride = w * 4
    raw = b"".join(b"\x00" + bytes(px[y * stride:(y + 1) * stride]) for y in range(h))

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))


def _ink_rows(alpha, w, h):
    """First and one-past-last rows that have any ink."""
    blank = bytes(w)
    top = next((y for y in range(h) if alpha[y * w:(y + 1) * w] != blank), 0)
    bottom = next((y + 1 for y in range(h - 1, -1, -1) if alpha[y * w:(y + 1) * w] != blank), h)
    return top, max(top + 1, bottom)


def _hex(color):
    color = color.lstrip("#")
    return tuple(int(color[i:i + 2], 16) for i in (0, 2, 4))


def draw(text, face, px, color, width=None, align="right"):
    """(png_bytes, width_pt, height_pt) or None. width=None: one line, as wide as
    the text. Otherwise the text wraps to `width` points."""
    if _gdi is None or not text:
        return None
    sp = int(px * SCALE)
    flags = DT_NOPREFIX | DT_RTLREADING | {"right": DT_RIGHT, "center": DT_CENTER}.get(align, DT_RIGHT)
    flags |= DT_WORDBREAK if width else DT_SINGLELINE
    dc = _gdi.CreateCompatibleDC(None)
    font = _font(face, sp)
    old_font = _gdi.SelectObject(dc, font)
    bmp = None
    try:
        rect = wintypes.RECT(0, 0, int((width or 4000) * SCALE), 0)
        _user.DrawTextW(dc, text, -1, ctypes.byref(rect), flags | DT_CALCRECT)
        w = int(width * SCALE) if width else rect.right - rect.left + sp // 4
        pad = sp // 6                               # room for marks above and below
        h = rect.bottom - rect.top + 2 * pad
        if w <= 0 or h <= 0 or w * h > 12_000_000:
            return None
        bi = _BITMAPINFOHEADER(ctypes.sizeof(_BITMAPINFOHEADER), w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
        bits = ctypes.c_void_p()
        bmp = _gdi.CreateDIBSection(dc, ctypes.byref(bi), 0, ctypes.byref(bits), None, 0)
        if not bmp or not bits:
            return None
        old_bmp = _gdi.SelectObject(dc, bmp)
        ctypes.memset(bits, 0, w * h * 4)
        _gdi.SetBkMode(dc, 1)                       # transparent
        _gdi.SetTextColor(dc, 0x00FFFFFF)
        box = wintypes.RECT(sp // 8 if not width else 0, pad, w - (0 if width else sp // 8), h - pad)
        _user.DrawTextW(dc, text, -1, ctypes.byref(box), flags)
        raw = ctypes.string_at(bits, w * h * 4)
        _gdi.SelectObject(dc, old_bmp)
        alpha = raw[1::4]                           # the green channel: white text, so brightness
        top, bottom = _ink_rows(alpha, w, h)        # crop the font's empty line space above and below
        margin = max(2, sp // 12)
        top, bottom = max(0, top - margin), min(h, bottom + margin)
        alpha, h = alpha[top * w:bottom * w], bottom - top
        h -= h % SCALE                              # whole points at 1x
        alpha = alpha[:h * w]
        return _png(w, h, _hex(color), alpha), w / SCALE, h / SCALE
    finally:
        _gdi.SelectObject(dc, old_font)
        _gdi.DeleteObject(font)
        if bmp:
            _gdi.DeleteObject(bmp)
        _gdi.DeleteDC(dc)


class Renderer:
    """Turns Arabic text into Fenn image nodes, with a small memory cache."""

    def __init__(self, cache_items=48):
        self.face, self.boost = None, 1.0
        self._cache = OrderedDict()
        self._max = cache_items

    def use(self, face):
        """Picks a face by name, or the best installed one; None means plain text nodes."""
        fonts = available()
        pick = next((f for f in fonts if f[1] == face), None)
        if face == "system":
            pick = None
        elif pick is None and fonts:
            pick = fonts[0]
        self.face, self.boost = (pick[1], pick[2]) if pick else (None, 1.0)
        return self.face

    def image(self, text, size, color, width=None, align="right"):
        """{"png_b64", "w", "h"} or None (no font, or drawing failed)."""
        if not self.face:
            return None
        px = SIZES.get(size, 22) * self.boost
        key = (text, self.face, round(px, 1), color, width, align)
        hit = self._cache.get(key)
        if hit:
            self._cache.move_to_end(key)
            return hit
        try:
            out = draw(text, self.face, px, color, width, align)
        except (OSError, ValueError, ctypes.ArgumentError):
            out = None
        if not out:
            return None
        png, w, h = out
        hit = {"b64": base64.b64encode(png).decode("ascii"), "w": round(w), "h": round(h)}
        self._cache[key] = hit
        while len(self._cache) > self._max:
            self._cache.popitem(last=False)
        return hit
