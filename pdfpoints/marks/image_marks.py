"""Markers drawn as small images.

Some programs draw each marker as a little picture rather than a path:
Excel for Mac exports gradient-filled markers as an image with a soft mask
(the mask gives the marker's shape), often with a second, larger and faint
black image under it as a drop shadow.  The interpreter records every image
no bigger than 30 pt (`image_marks`); here each one is decoded and:
  * faint images (no pixel more than half opaque) are shadows or glows and
    are dropped;
  * the shape is read from the opaque pixels (alpha >= 1/2): square,
    circle, diamond or triangle, or "image" when none fits;
  * the colour is the most common colour of the opaque pixels (a gradient
    marker's border has the series colour), replaced by the colour of a
    data line with a corner at the marker's centre when there is one (the
    line's colour is exact and is the colour of the legend key);
  * the data point is the centre of the image's box: programs centre the
    picture on the point.
Only 8-bit images with raw (Flate, LZW, ...) data in a grey, RGB or CMYK
space are read; JPEG images and palettes are skipped.
"""

from __future__ import annotations

import collections
from typing import Any

from pdfminer.pdftypes import resolve1

from ..geometry import vertices
from ..model import RGB, Path, Symbol


def _decoded(st: Any) -> bytes | None:
    try:
        data: bytes | None = st.get_data()
        return data
    except MemoryError:            # (running out is no fault of the file: memory.py)
        raise
    except Exception:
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


def _jpeg_pixels(raw: bytes | None, w: int, h: int) -> tuple[bytes, int] | tuple[None, None]:
    """(bytes, components) of a JPEG of w x h pixels, decoded with Pillow
    (gray or RGB; CMYK made RGB); (None, None) if Pillow is missing or the
    image does not decode to that size."""
    if not raw:
        return None, None
    try:
        import io
        from PIL import Image
        img: Any = Image.open(io.BytesIO(raw))
        img = img.convert("L" if img.mode in ("L", "1") else "RGB")
    except MemoryError:            # (running out is no fault of the file: memory.py)
        raise
    except Exception:
        return None, None
    if img.size != (w, h):
        return None, None
    return img.tobytes(), (1 if img.mode == "L" else 3)


_ROW_SAMPLES = 64   # rows sampled across a strip before reading it whole
_ROW_UNEVEN = 0.02  # a row uneven by over 2% of full scale is no strip


def rows_uneven(xobj: Any, samples: int = _ROW_SAMPLES) -> bool:
    """A quick look at a long thin image before it is read whole: True if
    one of a few rows across it (first, last and evenly between) holds
    pixels further apart than 0.02 in some component - then it is no
    colour strip (colourbar.colour_strip).  False when it may be one, or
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
    if "DCTDecode" in filters:
        if filters[-1] != "DCTDecode":
            return False
        data, n = _jpeg_pixels(_decoded(xobj), w, h)
    else:
        n = _components(xobj.get("ColorSpace"))
        if n not in (1, 3):
            return False            # (CMYK: near components may differ in RGB)
        data = _decoded(xobj)
    if data is None or n is None or len(data) < w * h * n:
        return False
    lim = _ROW_UNEVEN * 255
    count = w if h < w else h                 # rows across the strip
    for r in sorted({round(k * (count - 1) / (samples - 1)) for k in range(samples)}):
        if h >= w:
            row = data[r * w * n:(r + 1) * w * n]
        else:
            row = b"".join(data[(c * w + r) * n:(c * w + r + 1) * n] for c in range(h))
        first = row[:n]
        if any(abs(row[k] - first[k % n]) > lim for k in range(len(row))):
            return True
    return False


_WHITE = 0.95  # pixels lighter than 0.95 in every channel are background


def read_image(xobj: Any) -> tuple | None:
    """(width, height, [(r, g, b)] per pixel, [alpha 0..1] per pixel), rows
    top to bottom; None if the image cannot be read."""
    filters = _filters(xobj)
    if any(f in ("JPXDecode", "JBIG2Decode", "CCITTFaxDecode") for f in filters):
        return None
    w, h = resolve1(xobj.get("Width")), resolve1(xobj.get("Height"))
    if resolve1(xobj.get("BitsPerComponent")) != 8 or not isinstance(w, int) or not isinstance(h, int):
        return None
    palette = _palette(xobj.get("ColorSpace"))
    n = 1 if palette else _components(xobj.get("ColorSpace"))
    if "DCTDecode" in filters:
        # a JPEG (Word's pictures of MATLAB heat maps and colour bars,
        # 2020.01.30.927558.full-048), read with Pillow when installed
        if palette or filters[-1] != "DCTDecode":
            return None
        data, n = _jpeg_pixels(_decoded(xobj), w, h)
    else:
        data = _decoded(xobj) if n else None
    if data is None or n is None or len(data) < w * h * n:
        return None
    if palette:
        # (an indexed image: matplotlib's colour bars, 2308.04785-006)
        data = bytes(b for k in range(w * h) for b in palette[min(data[k], len(palette) - 1)])
        n = len(palette[0])
    rgb = []
    for k in range(w * h):
        px = data[k * n:(k + 1) * n]
        if n == 1:
            rgb.append((px[0] / 255.0,) * 3)
        elif n == 3:
            rgb.append((px[0] / 255.0, px[1] / 255.0, px[2] / 255.0))
        else:
            c, m, y, kk = (v / 255.0 for v in px)
            rgb.append(((1 - c) * (1 - kk), (1 - m) * (1 - kk), (1 - y) * (1 - kk)))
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


_MARK_MIN_PX = 3       # an image marker is 3 pixels or more each way
_MARK_ASPECT_LO = 0.6  # and 0.6 to 1.6 times as wide as tall
_MARK_ASPECT_HI = 1.6  # (the widest)
_SQUARE_FILL = 0.88    # a square fills 88% of its box or more
_TIP_FRAC = 0.45       # a triangle's tip row: at most 0.45 of its width
_BASE_FRAC = 0.75      # its base row: 0.75 of it or more
_WAIST_LO = 0.3        # a diamond's widest row 0.3 to 0.7 of its height
_WAIST_HI = 0.7        # (the lowest waist)
_DIAMOND_FILL = 0.68   # a diamond fills under 68% (a circle more)


def _shape(grid: list[list[bool]]) -> str:
    """The marker shape of a boolean grid (rows top to bottom on the page)."""
    rows = [r for r in grid if any(r)]
    if not rows:
        return "image"
    cols = [i for i in range(len(grid[0])) if any(r[i] for r in rows)]
    x0, x1 = cols[0], cols[-1]
    W, H = x1 - x0 + 1, len(rows)
    widths = [sum(r[x0:x1 + 1]) for r in rows]
    fill = sum(widths) / float(W * H)
    if W < _MARK_MIN_PX or H < _MARK_MIN_PX or not _MARK_ASPECT_LO <= W / float(H) <= _MARK_ASPECT_HI:
        return "image"
    k = max(1, H // 5)
    top, bottom = sum(widths[:k]) / float(k), sum(widths[-k:]) / float(k)
    widest = max(range(H), key=lambda j: widths[j])
    if fill >= _SQUARE_FILL:
        return "square"
    if (top <= _TIP_FRAC * W and bottom >= _BASE_FRAC * W) or (bottom <= _TIP_FRAC * W and top >= _BASE_FRAC * W):
        return "triangle"
    if top <= _TIP_FRAC * W and bottom <= _TIP_FRAC * W and _WAIST_LO <= widest / float(H - 1 or 1) <= _WAIST_HI:
        return "diamond" if fill < _DIAMOND_FILL else "circle"
    return "image"


_SOFT_MIN_PX = 5      # an anti-aliased disc is 5 pixels or more
_SOFT_CORNER = 0.3    # its corners under 0.3 opaque
_SOFT_FILL_LO = 0.65  # it fills 65 to 90% of its box
_SOFT_FILL_HI = 0.9   # (the fullest disc)
_SOFT_ENDS = 0.75     # its end rows under 0.75 of its width


def _soft_round(w: int, h: int, rgb: list[RGB]) -> str | None:
    """An anti-aliased disc drawn on white with no mask: every pixel but
    pure white counts as ink, so it reads as a square (or as nothing) by its
    opaque pixels.  Teaching-disciplined-softdev-008 draws its blue markers
    as 10 x 9 pixel images.  Weighing each pixel by its ink (1 - its
    lightest channel): a disc has empty corners (each under 0.3) and covers
    65% to 90% of its box, with no row of the top or bottom fifth filled
    to three quarters (a square does; a diamond covers about half).
    Returns "circle" or None."""
    if w < _SOFT_MIN_PX or h < _SOFT_MIN_PX or not _MARK_ASPECT_LO <= w / float(h) <= _MARK_ASPECT_HI:
        return None
    ink = [[1.0 - min(rgb[j * w + i]) for i in range(w)] for j in range(h)]
    corners = (ink[0][0], ink[0][w - 1], ink[h - 1][0], ink[h - 1][w - 1])
    fill = sum(map(sum, ink)) / float(w * h)
    k = max(1, h // 5)
    ends = ink[:k] + ink[-k:]
    if max(corners) < _SOFT_CORNER and _SOFT_FILL_LO <= fill <= _SOFT_FILL_HI and all(sum(r) < _SOFT_ENDS * w for r in ends):
        return "circle"
    return None


_SHADOW_PT = 0.05    # a shadow's offset stroke is under 0.05 pt one way
_OPAQUE = 0.5        # a pixel 50% opaque or more is part of the marker
_MATCH_SIZES = 0.15  # an image marker matches a shape within 0.15 of its size


def image_symbols(marks: list[dict], paths: list[Path]) -> list[Symbol]:
    """Symbol dicts for the images among `marks` that are markers."""
    if not marks:
        # (the corner table below took 330 MB on 1-s2.0-S1383762124002030's
        # page 9, a page of no pictures and half a million stroked circles)
        return []
    # corners of stroked data lines: they give a marker its exact colour
    corners = collections.defaultdict(list)      # rounded corner -> stroke colours
    for p in paths:
        if p["stroke"] and not p["fill"]:
            for sp in p["subpaths"]:
                if len(sp["segs"]) >= 1:
                    vs = vertices(sp)
                    # the dots and lines of a grid are no data line:
                    # Teaching-disciplined-softdev-008's dotted grid runs
                    # through every marker, and its silver dots gave the
                    # blue markers their colour
                    xs, ys = [q[0] for q in vs], [q[1] for q in vs]
                    if len(sp["segs"]) == 1 and (max(xs) - min(xs) < _SHADOW_PT or max(ys) - min(ys) < _SHADOW_PT):
                        continue
                    for q in vs:
                        corners[(round(q[0]), round(q[1]))].append((q, p["stroke_rgb"]))
    out: list[Symbol] = []
    cache = {}
    for m in marks:
        key = id(m["xobj"])
        if key not in cache:
            cache[key] = read_image(m["xobj"])
        img = cache[key]
        if img is None:
            continue
        w, h, rgb, alpha = img
        if max(alpha) < _OPAQUE:
            continue                        # a shadow or a glow
        a, b, c, d = m["ctm"][:4]
        if abs(b) > 1e-6 or abs(c) > 1e-6 or a == 0 or d == 0:
            shape = "image"                 # (turned images: shape not read)
        else:
            # image rows run top to bottom when d > 0; columns left to right when a > 0
            grid = [[alpha[j * w + i] >= _OPAQUE for i in range(w)] for j in range(h)]
            if d < 0:
                grid.reverse()
            if a < 0:
                grid = [r[::-1] for r in grid]
            shape = _shape(grid)
            if resolve1(m["xobj"].get("SMask")) is None and shape in ("square", "image"):
                shape = _soft_round(w, h, rgb) or shape
        opaque = [rgb[k] for k in range(w * h) if alpha[k] >= _OPAQUE]
        colour: Any = collections.Counter(     # (the picture's commonest colour, rounded)
            tuple(round(v, 3) for v in c) for c in opaque).most_common(1)[0][0]
        x0, y0, x1, y1 = m["box"]
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        # the opaque part's size: pixels times their size on the page
        xs = [k % w for k in range(w * h) if alpha[k] >= _OPAQUE]
        ys = [k // w for k in range(w * h) if alpha[k] >= _OPAQUE]
        size = max((max(xs) - min(xs) + 1) / float(w) * (x1 - x0),
                   (max(ys) - min(ys) + 1) / float(h) * (y1 - y0))
        tol = _MATCH_SIZES * size
        near = [rgb_ for q, rgb_ in corners.get((round(cx), round(cy)), ())
                if abs(q[0] - cx) <= tol and abs(q[1] - cy) <= tol]
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                if dx or dy:
                    near += [rgb_ for q, rgb_ in corners.get((round(cx) + dx, round(cy) + dy), ())
                             if abs(q[0] - cx) <= tol and abs(q[1] - cy) <= tol]
        if near:
            colour = collections.Counter(near).most_common(1)[0][0]
        out.append({"shape": shape, "filled": True, "rgb": colour, "cx": cx, "cy": cy,
                    "size": size, "idx": m["idx"], "clip": m["clip"], "tool": m["tool"],
                    "res": None, "image": True})
    return out

