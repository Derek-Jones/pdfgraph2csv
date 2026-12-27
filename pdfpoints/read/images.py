"""Pictures read as pixels: decoding an image XObject's samples (filters,
palettes, JPEG), whether it holds one value (one_value) or uneven rows
(rows_uneven), its pixels as colours (read_image), and a one-row or
one-column picture read as a colour strip (strip_pixels, colour_strip).

The interpreter reads pictures as it draws a page; the marker and colour
bar readers (marks.image_marks, charts.colourbar) take what it found.
Moved here from marks/image_marks.py and charts/colourbar.py
(2026-12-08); its thresholds are named by this module.
"""

from __future__ import annotations

from typing import Any

from pdfminer.pdftypes import resolve1

from ..model import RGB, ColourStrip, Matrix
from ..untrusted import tolerate


def _decoded(st: Any) -> bytes | None:
    try:
        data: bytes | None = st.get_data()
        return data
    except Exception as fault:  # noqa: BLE001 - malformed PDF data can raise anything
        tolerate(fault, "read.images._decoded")
        return None


_ONE_VALUE_MAX_BYTES = 4 << 20  # pictures of up to 4 MB decoded are looked at


def one_value(xobj: Any) -> bool:
    """Is a picture one value throughout (every byte of its decoded samples
    alike, not a JPEG, at most 4 MB)?  Such a picture is a plain box or
    shadow, no data (boxer 45: Excel's all-black stencil and its shadow
    under the plot)."""
    w, h = resolve1(xobj.get("Width")), resolve1(xobj.get("Height"))
    bpc = resolve1(xobj.get("BitsPerComponent")) or 1
    if not isinstance(w, int) or not isinstance(h, int) or not isinstance(bpc, int) or \
            w * h * max(bpc, 8) // 8 * 4 > _ONE_VALUE_MAX_BYTES or \
            any(f in ("DCTDecode", "JPXDecode") for f in _filters(xobj)):
        return False
    data = _decoded(xobj)
    if not data:
        return False
    if bpc < 8:
        # (the bits padding each row may differ: the rows' whole bytes)
        row = (w * bpc + 7) // 8
        full = (w * bpc) // 8
        return full > 0 and len({data[i:i + full] for i in range(0, len(data) - row + 1, row)}) == 1 and \
            len(set(data[:full])) == 1
    return len(set(data)) == 1


def _components(cs: Any) -> int | None:
    """Colour components of a colour space, or None if unsupported."""
    cs = resolve1(cs)
    name = getattr(cs, "name", None)
    if name in ("DeviceGray", "CalGray", "G"):
        return 1
    if name in ("DeviceRGB", "CalRGB", "RGB"):
        return 3
    if name in ("DeviceCMYK", "CMYK"):
        return 4
    if isinstance(cs, list) and cs:
        kind = getattr(resolve1(cs[0]), "name", None)
        if kind == "ICCBased":
            n = resolve1(resolve1(cs[1]).get("N"))
            return n if n in (1, 3, 4) else None
        if kind in ("CalRGB", "CalGray"):
            return 3 if kind == "CalRGB" else 1
    return None


def _palette(cs: Any) -> list[tuple[int, ...]] | None:
    """The colours of an /Indexed colour space as byte tuples, or None."""
    cs = resolve1(cs)
    if not (isinstance(cs, list) and len(cs) == 4 and getattr(resolve1(cs[0]), "name", None) == "Indexed"):
        return None
    n = _components(cs[1])
    look = resolve1(cs[3])
    if n is None:
        return None
    if hasattr(look, "get_data"):
        look = _decoded(look)
    if isinstance(look, str):
        look = look.encode("latin-1")
    if not isinstance(look, (bytes, bytearray)) or len(look) < n:
        return None
    return [tuple(look[i:i + n]) for i in range(0, len(look) - n + 1, n)]


def _filters(st: Any) -> list[str]:
    f = resolve1(st.get("Filter"))
    fs = f if isinstance(f, list) else [f] if f is not None else []
    return [getattr(resolve1(x), "name", str(x)) for x in fs]


def _jpeg_pixels(raw: bytes | None, w: int, h: int) -> tuple[bytes, int] | None:
    """(bytes, components) of a JPEG of w x h pixels, decoded with Pillow
    (gray or RGB; CMYK made RGB); None if Pillow is missing or the
    image does not decode to that size."""
    if not raw:
        return None
    try:
        import io

        from PIL import Image
        img: Any = Image.open(io.BytesIO(raw))
        img = img.convert("L" if img.mode in ("L", "1") else "RGB")
    except Exception as fault:  # noqa: BLE001 - malformed PDF data can raise anything
        tolerate(fault, "read.images._jpeg_pixels")
        return None
    if img.size != (w, h):
        return None
    return img.tobytes(), (1 if img.mode == "L" else 3)


_ROW_SAMPLES = 64   # rows sampled across a strip before reading it whole
_ROW_UNEVEN = 0.02  # a row uneven by over 2% of full scale is no strip


def rows_uneven(xobj: Any, samples: int = _ROW_SAMPLES) -> bool:
    """A quick look at a long thin image before it is read whole: True if
    one of a few rows across it (first, last and evenly between) holds
    pixels further apart than 0.02 in some component - then it is no
    colour strip (colour_strip).  False when it may be one, or
    when the image is not plain 8-bit grey or RGB data (palettes, CMYK:
    read whole).  2407.03385v3's ten 15 016 x 1 252 pictures were each
    turned into 19 million colour tuples to learn that (and their PNG
    predictors undone in Python: document.py now has qpdf undo them).  A
    JPEG is looked at decoded to bytes (as read_image decodes it):
    3624062.3624200's 14 400 x 1 200 screenshot on page 8 was read whole,
    17 million tuples, 3.3 GB."""
    filters = _filters(xobj)
    if any(f in ("JPXDecode", "JBIG2Decode", "CCITTFaxDecode") for f in filters):
        return False
    w, h = resolve1(xobj.get("Width")), resolve1(xobj.get("Height"))
    if resolve1(xobj.get("BitsPerComponent")) != 8 or not isinstance(w, int) or not isinstance(h, int) or \
            _palette(xobj.get("ColorSpace")):
        return False
    data: bytes | None
    n: int | None
    if "DCTDecode" in filters:
        if filters[-1] != "DCTDecode":
            return False
        data, n = _jpeg_pixels(_decoded(xobj), w, h) or (None, 0)
    else:
        n = _components(xobj.get("ColorSpace"))
        if n not in (1, 3):
            return False            # (CMYK: near components may differ in RGB)
        data = _decoded(xobj)
    if data is None or len(data) < w * h * n:
        return False
    wide = min(h, w) >= _STRIP_WIDE
    lim = (_STRIP_EVEN_WIDE if wide else _ROW_UNEVEN) * 255
    count = max(h, w)                 # rows across the strip
    for r in sorted({round(k * (count - 1) / (samples - 1)) for k in range(samples)}):
        if h >= w:
            row = data[r * w * n:(r + 1) * w * n]
        else:
            row = b"".join(data[(c * w + r) * n:(c * w + r + 1) * n] for c in range(h))
        if wide:
            row = row[_STRIP_EDGE * n:len(row) - _STRIP_EDGE * n]   # (colour_strip)
        mid = (len(row) // n // 2) * n if wide else 0   # (a wide strip's: its middle, colour_strip)
        first = row[mid:mid + n]
        if any(abs(row[k] - first[k % n]) > lim for k in range(len(row))):
            return True
    return False


_WHITE = 0.95  # pixels lighter than 0.95 in every channel are background


def _rgb_pixels(data: bytes, comps: int, count: int) -> list[RGB]:
    """The first `count` pixels of 8-bit data of 1 (grey), 3 (RGB) or 4
    (CMYK) components each, as RGB 0..1.  Pixels of one colour share one
    tuple (1529145-001: a scanned page of 8.4 million grey pixels, a tuple
    each, held 740 MB)."""
    if comps == 1:
        greys: list[RGB] = [(v / 255.0,) * 3 for v in range(256)]
        return [greys[v] for v in data[:count]]
    known: dict[bytes, RGB] = {}
    rgb: list[RGB] = []
    for k in range(0, count * comps, comps):
        px = data[k:k + comps]
        colour = known.get(px)
        if colour is None:
            if comps == 3:
                colour = (px[0] / 255.0, px[1] / 255.0, px[2] / 255.0)
            else:
                c, m, y, kk = (v / 255.0 for v in px)
                colour = ((1 - c) * (1 - kk), (1 - m) * (1 - kk), (1 - y) * (1 - kk))
            known[px] = colour
        rgb.append(colour)
    return rgb


def _unpacked(data: bytes, bits: int, w: int, h: int) -> bytes:
    """An indexed image's samples of 1, 2 or 4 bits, packed in rows of whole
    bytes, one to a byte."""
    per, mask = (w * bits + 7) // 8, (1 << bits) - 1
    if len(data) < per * h:
        return b""
    return bytes(data[r * per + k * bits // 8] >> (8 - bits - k * bits % 8) & mask for r in range(h) for k in range(w))


def read_image(xobj: Any, *, tile: bool = False) -> tuple | None:
    """(width, height, [(r, g, b)] per pixel, [alpha 0..1] per pixel), rows
    top to bottom; None if the image cannot be read.  `tile`: a fill
    pattern's, which may be an indexed one of 1, 2 or 4 bits
    (3297663.3310314-007's hatched fills, 32 x 32 tiles of two colours)."""
    filters = _filters(xobj)
    if any(f in ("JPXDecode", "JBIG2Decode", "CCITTFaxDecode") for f in filters):
        return None
    w, h = resolve1(xobj.get("Width")), resolve1(xobj.get("Height"))
    palette = _palette(xobj.get("ColorSpace"))
    bits = resolve1(xobj.get("BitsPerComponent"))
    if bits != 8 and not (tile and palette and bits in (1, 2, 4)) or not isinstance(w, int) or not isinstance(h, int):
        return None
    n = 1 if palette else _components(xobj.get("ColorSpace"))
    if "DCTDecode" in filters:
        # a JPEG (Word's pictures of MATLAB heat maps and colour bars,
        # 2020.01.30.927558.full-048), read with Pillow when installed
        if palette or filters[-1] != "DCTDecode":
            return None
        data, n = _jpeg_pixels(_decoded(xobj), w, h) or (None, 0)
    else:
        data = _decoded(xobj) if n else None
        if data is not None and bits != 8:
            data = _unpacked(data, bits, w, h)
    if data is None or n is None or len(data) < w * h * n:
        return None
    if palette:
        # (an indexed image: matplotlib's colour bars, 2308.04785-006)
        data = bytes(b for k in range(w * h) for b in palette[min(data[k], len(palette) - 1)])
        n = len(palette[0])
    rgb = _rgb_pixels(data, n, w * h)
    alpha = [1.0] * (w * h)
    sm = resolve1(xobj.get("SMask"))
    if sm is not None:
        sw, shh = resolve1(sm.get("Width")), resolve1(sm.get("Height"))
        sd = _decoded(sm)
        if resolve1(sm.get("BitsPerComponent")) != 8 or sd is None or \
                not isinstance(sw, int) or not isinstance(shh, int) or len(sd) < sw * shh:
            return None
        # (a mask may have its own resolution: sampled at each pixel)
        alpha = [sd[min(shh - 1, j * shh // h) * sw + min(sw - 1, i * sw // w)] / 255.0
                 for j in range(h) for i in range(w)]
    else:
        # no mask: white is the ground the marker was drawn on
        alpha = [0.0 if min(c) > _WHITE else 1.0 for c in rgb]
    return w, h, rgb, alpha


_PNG_PREDICTORS = 10  # PNG predictors are 10 and up


def strip_pixels(data: bytes, w: int, h: int, predictor: int = 1) -> list[RGB] | None:
    """[(r, g, b)] of an 8-bit image one pixel wide or tall, its bytes
    `data` (decoded, maybe with PNG predictors: Predictor >= 10); gray, RGB
    and CMYK by their length.  None if the bytes do not fit."""
    n = w * h
    rows = h
    if predictor >= _PNG_PREDICTORS:
        # each row: a filter byte, then the row's bytes
        per = len(data) // rows - 1 if rows else 0
        comps = per // w if w else 0
        if comps not in (1, 3, 4) or (per + 1) * rows != len(data):
            return None
        out, prev = bytearray(), bytearray(per)
        for r in range(rows):
            f = data[r * (per + 1)]
            row = bytearray(data[r * (per + 1) + 1:(r + 1) * (per + 1)])
            for i in range(per):
                left = row[i - comps] if i >= comps else 0
                up = prev[i]
                ul = prev[i - comps] if i >= comps else 0
                if f == 1:
                    row[i] = (row[i] + left) & 255
                elif f == 2:
                    row[i] = (row[i] + up) & 255
                elif f == 3:
                    row[i] = (row[i] + (left + up) // 2) & 255
                elif f == 4:
                    p = left + up - ul
                    pa, pb, pc = abs(p - left), abs(p - up), abs(p - ul)
                    pr = left if pa <= pb and pa <= pc else (up if pb <= pc else ul)
                    row[i] = (row[i] + pr) & 255
            out += row
            prev = row
        data = bytes(out)
    comps = len(data) // n if n else 0
    if comps not in (1, 3, 4) or comps * n != len(data):
        return None
    return _rgb_pixels(data, comps, n)


_STRIP_EVEN = 0.02  # a strip's rows are even within 0.02 (of 1)
# (a strip 8 pixels across or more: its 2 edge pixels each side may blend
# into the page, its others be even within 0.06 - JPEG's noise:
# 10.1515_lingvan-2022-0035-004's 58 x 628 JPEG colour bar, white at one
# side, its rows up to 13/255 apart within)
_STRIP_WIDE = 8           # a wide strip: 8 pixels across or more (10.1515_lingvan-2022-0035-004: 58)
_STRIP_EDGE = 2           # its 2 edge pixels each side may blend into the page (10.1515_lingvan-2022-0035-004)
_STRIP_EVEN_WIDE = 0.06   # its rows even within 0.06 of their middle pixel (10.1515_lingvan-2022-0035-004: 0.051)


def colour_strip(image: tuple | None, ctm: Matrix) -> ColourStrip | None:
    """A long thin image (read_image's (w, h, rgb, alpha)) whose every row
    across it is one colour (within 0.02): a colour bar's gradient,
    its colours along its length (one pixel across), placed by `ctm`; else None.
    matplotlib draws its bars as such images (2308.04785-006: 47 x 945
    indexed pixels); ggplot's are one pixel wide already."""
    if not image:
        return None
    w, h, rgb, _ = image
    if h >= w:
        rows = [rgb[r * w:(r + 1) * w] for r in range(h)]
    else:
        rows = [[rgb[r * w + c] for r in range(h)] for c in range(w)]
    lim = _STRIP_EVEN
    if rows and len(rows[0]) >= _STRIP_WIDE:
        rows = [row[_STRIP_EDGE:len(row) - _STRIP_EDGE] for row in rows]
        lim = _STRIP_EVEN_WIDE
    for row in rows:
        ref = row[len(row) // 2] if lim == _STRIP_EVEN_WIDE else row[0]   # (a wide strip's: its middle)
        if any(max(abs(a - b) for a, b in zip(px, ref)) > lim for px in row):
            return None
    mid = [row[len(row) // 2] for row in rows]
    return {"w": 1 if h >= w else w, "h": h if h >= w else 1, "rgb": mid, "ctm": ctm}
