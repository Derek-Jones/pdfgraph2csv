"""extract.py: the independent measurement of a PDF, for pdf-habits.sh.

A simplified extractor, apart from pdfgraph2csv: pikepdf reads each page's
content (and the forms it draws), keeping the graphics state (CTM, q/Q, cm,
colours, width, cap, join, dash, clip) and records, per page:

  paints   every painted path: its page-space bounding box (of the control
           points: the marker centre is the centre of this box, before any
           stroke width), the paint operator, colours, width, cap, join,
           dash, the shape signature, the number of segments, the operator
           index, whether it came from a form (and the form's resource name),
           the active clip box, the marked-content tags around it, and the
           content-space numbers it was built from (for the decimals and the
           quantisation step)
  strokes  the straight strokes along x or y (axis_strokes): tick marks,
           axis lines, grid lines, each with its place across the stroke
  glyphs   text shown: font, size, page position of each string, the text
           render mode (3: invisible)
  images   image placements
  numbers  per page, the decimals of every number written in the content
           (histogram), trailing zeros, numbers written without a leading 0;
           the decimals apart per kind of operator (path coordinates, the
           translation of a placing cm, text positioning, colours, other);
           and the stream decimals as pdfgraph2csv computes them
           (read/tokenizer.coordinate_decimals: the 95th percentile of the
           decimals in the raw stream, colour operands left out) for the
           page's content and for each form drawn
  vertices for a stroked open path of straight segments (a data line), its
           page-space vertices (at most MAX_VERTS); for a filled
           axis-aligned rectangle (a bar) the flag axis_rect
  features the fingerprint features of the file and the page

Usage: python3 -I extract.py IN.pdf OUT.json
"""
import json
import math
import re
import sys
from collections import Counter
from decimal import Decimal

import pikepdf

ID = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
MAX_VERTS = 600
EXTRACTOR_VERSION = 5     # 5: straight strokes along the axes (ticks, axis lines); 2: decimals per operator kind, pdfgraph2csv's stream decimals, vertices, rectangles; 3: several rectangles in one path; 4: drawing forms (glyph forms, glyphs by Tm or TJ, plus outlines, zero-length strokes, page background, control codes)

# pdfgraph2csv's read/tokenizer.coordinate_decimals, copied: the decimals a
# stream's numbers are written with, as pdfgraph2csv judges them
_P2C_DECIMALS = re.compile(rb"[0-9]\.([0-9]+)|[^0-9]\.([0-9]+)")
_P2C_COLOUR_OPERANDS = re.compile(rb"(?:[+-]?(?:\d+\.?\d*|\.\d+)[ \t\r\n\f]+){1,4}(?:rg|RG|g|G|k|K|scn|SCN|sc|SC)(?![^ \t\r\n\f\[\]<>()/%{}])")
_P2C_SAMPLE, _P2C_SHARE, _P2C_MAX = 2000000, 0.95, 12

OP_KIND = {"m": "path", "l": "path", "c": "path", "v": "path", "y": "path", "re": "path",
           "cm": "cm", "Tm": "text", "Td": "text", "TD": "text", "TL": "text", "Tc": "text",
           "Tw": "text", "Tz": "text", "Ts": "text", "Tf": "text", "TJ": "text", "'": "text", '"': "text",
           "rg": "colour", "RG": "colour", "g": "colour", "G": "colour", "k": "colour", "K": "colour",
           "sc": "colour", "SC": "colour", "scn": "colour", "SCN": "colour"}


def p2c_decimals(data):
    """pdfgraph2csv's coordinate_decimals of raw stream bytes."""
    counts = {}
    data = _P2C_COLOUR_OPERANDS.sub(b" ", data[:_P2C_SAMPLE])
    for m in _P2C_DECIMALS.finditer(data):
        n = len(m.group(1) or m.group(2))
        counts[n] = counts.get(n, 0) + 1
    total = sum(counts.values())
    if not total:
        return 0
    seen = 0
    for n in sorted(counts):
        seen += counts[n]
        if seen >= _P2C_SHARE * total:
            return min(n, _P2C_MAX)
    return min(max(counts), _P2C_MAX)


def stream_bytes(page_dict):
    """The decoded content of a page: its streams joined, as pdfgraph2csv
    joins them."""
    try:
        c = page_dict.get("/Contents")
        if c is None:
            return b""
        if isinstance(c, pikepdf.Array):
            return b"\n".join(s.read_bytes() for s in c)
        return c.read_bytes()
    except Exception:
        return b""


def mul(m, n):
    a, b, c, d, e, f = m
    A, B, C, D, E, F = n
    return (a * A + b * C, a * B + b * D, c * A + d * C, c * B + d * D,
            e * A + f * C + E, e * B + f * D + F)


def apply(m, x, y):
    a, b, c, d, e, f = m
    return (a * x + c * y + e, b * x + d * y + f)


def scale_of(m):
    a, b, c, d, _, _ = m
    return math.sqrt(abs(a * d - b * c)) or 1.0


def fnum(o):
    try:
        return float(o)
    except Exception:
        return 0.0


def decimals_of(o):
    """The decimals written for a number operand (pikepdf keeps reals as
    Decimal, digits as written)."""
    if isinstance(o, Decimal):
        t = o.as_tuple()
        return max(0, -t.exponent) if isinstance(t.exponent, int) else 0
    return 0


def hexcol(vals):
    if vals is None:
        return None
    v = [min(1.0, max(0.0, x)) for x in vals]
    if len(v) == 1:
        v = v * 3
    elif len(v) == 4:
        c, m, y, k = v
        v = [(1 - c) * (1 - k), (1 - m) * (1 - k), (1 - y) * (1 - k)]
    elif len(v) != 3:
        return None
    return "#%02x%02x%02x" % tuple(int(round(x * 255)) for x in v)


class GState:
    __slots__ = ("ctm", "fill", "stroke", "width", "cap", "join", "dash", "clip", "fill_alpha",
                 "stroke_alpha", "font", "size", "render", "fill_cs", "stroke_cs", "cm_dec", "cm_scale",
                 "place")

    def __init__(self):
        self.ctm = ID
        self.fill = [0.0]
        self.stroke = [0.0]
        self.width = 1.0
        self.cap = 0
        self.join = 0
        self.dash = ""
        self.clip = None
        self.fill_alpha = 1.0
        self.stroke_alpha = 1.0
        self.font = ""
        self.size = 0.0
        self.render = 0
        self.fill_cs = "DeviceGray"
        self.stroke_cs = "DeviceGray"
        self.cm_dec = None      # decimals of the last cm's translation, and the scale it is in
        self.cm_scale = 1.0
        self.place = None       # inside a form: (decimals, scale) of where it was placed

    def copy(self):
        g = GState()
        for k in self.__slots__:
            setattr(g, k, getattr(self, k))
        return g


PAINT = {"S": "S", "s": "s", "f": "f", "F": "f", "f*": "f*", "B": "B", "B*": "B*", "b": "b",
         "b*": "b*", "n": "n"}


class Page:
    def __init__(self, page, pno):
        self.pno = pno
        self.page = page
        self.paints = []
        self.glyphs = []
        self.images = []
        self.strokes = []           # straight strokes along the axes (axis_strokes)
        self.strokes_total = 0
        self.dec = Counter()
        self.trailing_zero = 0
        self.no_leading_zero = 0
        self.ops = Counter()
        self.bigrams = Counter()
        self.marked = Counter()
        self.forms = Counter()
        self.gs_names = Counter()
        self.font_res = Counter()
        self.clips = 0
        self.index = 0
        self.depth = 0
        self.dec_kind = {}          # kind of operator -> Counter of decimals
        self.form_p2c = {}          # form name -> pdfgraph2csv's stream decimals
        self.drawing = Counter()    # drawing forms seen (DRAWING_FORMS): name -> times
        try:
            self.mediabox = [fnum(v) for v in page.MediaBox]
        except Exception:
            self.mediabox = None


# drawing forms a producer writes, seen in its PDFs (pdf-stress bundles of
# 2026-12-17 and 2026-12-18; pdfgraph2csv reads each since): name -> what
DRAWING_FORMS = {
    "glyph_forms": "Type 3 glyphs beyond the font's 256 codes drawn as forms named F1-Font-glyph (matplotlib up to 3.6)",
    "glyph_per_tm": "text set one glyph per text matrix (Tm), each glyph placed on its own (LibreOffice's turned text)",
    "tj_single_glyphs": "TJ arrays of single glyphs with moves between (cairo's hinting at small sizes)",
    "plus_outlines": "plus and cross markers drawn as one filled outline of 12 corners (LibreOffice)",
    "zero_length_strokes": "stroked paths of no length, drawn as dots by their caps (R's ticks with tcl = 0)",
    "page_background": "a filled rectangle covering the page (ggplot2's plot background)",
    "control_codes": "text in a simple TrueType font shown with codes below 32: a subset renumbered from 1 "
                     "(LibreOffice); unreadable without its ToUnicode map (control_codes_no_tounicode counts those)",
}
GLYPH_FORM_RE = re.compile(r"^/F\d+-[^-]+-[A-Za-z0-9_.]+$")


def plus_like(vs):
    """Whether 12 corners outline a plus (four x and four y values holding
    2, 4, 4 and 2 corners, the inner two a thin arm about the middle), or
    the same turned 45 degrees (a cross)."""
    if len(vs) != 12:
        return False
    cx = sum(v[0] for v in vs) / 12.0
    cy = sum(v[1] for v in vs) / 12.0
    size = max(max(v[0] for v in vs) - min(v[0] for v in vs), max(v[1] for v in vs) - min(v[1] for v in vs)) or 1.0
    for c, s_ in ((1.0, 0.0), (math.sqrt(0.5), math.sqrt(0.5))):
        q = [((x - cx) * c + (y - cy) * s_, -(x - cx) * s_ + (y - cy) * c) for x, y in vs]
        ok = True
        for k in (0, 1):
            vals = sorted(v[k] for v in q)
            groups = []
            for v in vals:
                if groups and v - groups[-1][-1] <= 0.05 * size:
                    groups[-1].append(v)
                else:
                    groups.append([v])
            m = [sum(g) / len(g) for g in groups]
            if [len(g) for g in groups] != [2, 4, 4, 2] or not m[2] - m[1] < 0.35 * (m[3] - m[0]):
                ok = False
                break
        if ok:
            return True
    return False


TICK_MAX_PT = 15.0       # a tick mark is at most this long
LINE_MIN_PT = 20.0       # an axis line, a frame's side or a grid line: this long or more
LEVEL = 0.0087           # along an axis: within 0.5 degree
MAX_STROKES = 4000       # strokes kept per page


def axis_strokes(path, stroked):
    """The straight strokes of a painted path that run along x or y: tick
    marks, axis lines, grid lines.  Each is [orient, pos, lo, hi, kind]:
    "v" (upright: pos its x, lo..hi its y) or "h" (level: pos its y), pos
    the middle across the stroke; "0" a stroke of no length (pos its x, lo =
    hi its y).  kind "stroke", or "fill" for a thin filled rectangle.  A
    path may hold every tick of an axis (pgfplots, LibreOffice's Excel
    charts), so each subpath is looked at; the sides of an outline count
    from LINE_MIN_PT on (a marker's sides are no ticks)."""
    subs, cur = [], []
    for s, ps in path:
        if s == "re":
            if len(cur) > 1:
                subs.append(cur)
            subs.append(ps + [ps[0]])
            cur = []
        elif s == "m":
            if len(cur) > 1:
                subs.append(cur)
            cur = [ps[0]]
        elif s == "l":
            cur.append(ps[0])
        elif s == "c":
            cur = []
        elif s == "h" and len(cur) > 1:
            cur.append(cur[0])
    if len(cur) > 1:
        subs.append(cur)

    def level(a, b):
        dx, dy = abs(a[0] - b[0]), abs(a[1] - b[1])
        if dx <= LEVEL * dy:
            return ["v", (a[0] + b[0]) / 2, min(a[1], b[1]), max(a[1], b[1])]
        if dy <= LEVEL * dx:
            return ["h", (a[1] + b[1]) / 2, min(a[0], b[0]), max(a[0], b[0])]
        return None

    out = []
    for vs in subs:
        x0, y0, x1, y1 = path_bbox(vs)
        w, h = x1 - x0, y1 - y0
        if stroked:
            if max(w, h) < 1e-6:
                out.append(["0", x0, y0, y0, "stroke"])
            elif min(w, h) <= LEVEL * max(w, h):    # (one line, there and back or in pieces)
                out.append(level((x0, y0), (x1, y1)) + ["stroke"])
            else:
                for a, b in zip(vs, vs[1:]):
                    seg = level(a, b)
                    if seg and seg[3] - seg[2] >= LINE_MIN_PT:
                        out.append(seg + ["stroke"])
        elif len(vs) in (4, 5) and 0 < min(w, h) < max(w, h) / 3.0 and \
                all(level(a, b) for a, b in zip(vs, vs[1:]) if a != b):
            out.append((["v", (x0 + x1) / 2, y0, y1] if h > w else ["h", (y0 + y1) / 2, x0, x1]) + ["fill"])
    return out


def path_bbox(pts):
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return [min(xs), min(ys), max(xs), max(ys)]


def signature(segs, bbox):
    """The shape: the segment operators and the points relative to the box,
    rounded to a tenth of its size (the same marker drawn anywhere at any
    size has the same signature)."""
    w = max(bbox[2] - bbox[0], 1e-9)
    h = max(bbox[3] - bbox[1], 1e-9)
    s = max(w, h)
    out = []
    for op, pts in segs:
        out.append(op + "".join("%d,%d;" % (round((x - bbox[0]) / s * 10), round((y - bbox[1]) / s * 10))
                                for x, y in pts))
    return "|".join(out)


def walk(doc, pg, stream_owner, resources, gs, mc_stack, form_name, raw_text):
    try:
        instrs = pikepdf.parse_content_stream(stream_owner)
    except Exception as e:
        raw_text.append("error: %s" % e)
        return
    stack = []
    path = []          # (op, [page points]) segments
    content_pts = []   # content-space numbers of the path
    path_dec = []
    cur = (0.0, 0.0)
    start = (0.0, 0.0)
    pending_clip = False
    text_m = ID
    line_m = ID
    tl = 0.0
    prev = None
    tm_fresh = False   # a Tm since the last text shown: glyph_per_tm
    tm_run = 0         # single glyphs in a row in this BT, each after a Tm of its own
    for item in instrs:
        if isinstance(item, pikepdf.ContentStreamInlineImage):
            pg.images.append(dict(index=pg.index, inline=True,
                                  box=path_bbox([apply(gs.ctm, x, y) for x, y in ((0, 0), (1, 0), (0, 1), (1, 1))])))
            pg.index += 1
            continue
        operands, op = item.operands, str(item.operator)
        pg.index += 1
        pg.ops[op] += 1
        if prev is not None:
            pg.bigrams[prev + " " + op] += 1
        prev = op
        kind = OP_KIND.get(op, "other")
        kc = pg.dec_kind.setdefault(kind, Counter())
        nums = operands[4:6] if op == "cm" else (operands[0] if op == "TJ" and operands else operands)
        for o in nums:
            if isinstance(o, (Decimal, int)) and not isinstance(o, bool):
                kc[decimals_of(o)] += 1
        for o in operands:
            if isinstance(o, (Decimal, int)) and not isinstance(o, bool):
                if isinstance(o, Decimal):
                    d = decimals_of(o)
                    pg.dec[d] += 1
                    s = str(o)
                    if "." in s and s.endswith("0"):
                        pg.trailing_zero += 1
                    if s.startswith(".") or s.startswith("-."):
                        pg.no_leading_zero += 1
                else:
                    pg.dec[0] += 1
        n = [fnum(o) for o in operands]
        if op == "q":
            stack.append(gs.copy())
        elif op == "Q":
            if stack:
                gs = stack.pop()
        elif op == "cm" and len(n) == 6:
            gs.cm_dec = max(decimals_of(o) for o in operands[4:6])
            gs.cm_scale = scale_of(gs.ctm)
            gs.ctm = mul(tuple(n), gs.ctm)
        elif op == "w" and n:
            gs.width = n[0]
        elif op == "J" and n:
            gs.cap = int(n[0])
        elif op == "j" and n:
            gs.join = int(n[0])
        elif op == "d" and operands:
            try:
                arr = [fnum(v) for v in operands[0]]
            except Exception:
                arr = []
            gs.dash = " ".join("%g" % v for v in arr)
        elif op in ("rg", "g", "k"):
            gs.fill = n
        elif op in ("RG", "G", "K"):
            gs.stroke = n
        elif op in ("sc", "scn"):
            if n and all(isinstance(o, (Decimal, int)) for o in operands):
                gs.fill = n
        elif op in ("SC", "SCN"):
            if n and all(isinstance(o, (Decimal, int)) for o in operands):
                gs.stroke = n
        elif op == "cs" and operands:
            gs.fill_cs = str(operands[0])
        elif op == "CS" and operands:
            gs.stroke_cs = str(operands[0])
        elif op == "gs" and operands:
            name = str(operands[0])
            pg.gs_names[name] += 1
            try:
                eg = resources.ExtGState[name]
                if "/ca" in eg:
                    gs.fill_alpha = float(eg.ca)
                if "/CA" in eg:
                    gs.stroke_alpha = float(eg.CA)
                if "/LW" in eg:
                    gs.width = float(eg.LW)
            except Exception:
                pass
        elif op == "m" and len(n) == 2:
            cur = start = (n[0], n[1])
            path.append(("m", [apply(gs.ctm, *cur)]))
            content_pts.append(cur)
            path_dec += [decimals_of(o) for o in operands]
        elif op == "l" and len(n) == 2:
            cur = (n[0], n[1])
            path.append(("l", [apply(gs.ctm, *cur)]))
            content_pts.append(cur)
            path_dec += [decimals_of(o) for o in operands]
        elif op in ("c", "v", "y"):
            pts = [(n[i], n[i + 1]) for i in range(0, len(n) - 1, 2)]
            if pts:
                cur = pts[-1]
                path.append(("c", [apply(gs.ctm, *p) for p in pts]))
                content_pts += pts
                path_dec += [decimals_of(o) for o in operands]
        elif op == "h":
            path.append(("h", []))
            cur = start
        elif op == "re" and len(n) == 4:
            x, y, w, h = n
            corners = [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]
            path.append(("re", [apply(gs.ctm, *p) for p in corners]))
            content_pts += corners
            path_dec += [decimals_of(o) for o in operands]
        elif op in ("W", "W*"):
            pending_clip = True
        elif op in PAINT:
            pts = [p for _, ps in path for p in ps]
            if pending_clip and pts:
                bb = path_bbox(pts)
                gs.clip = bb if gs.clip is None else [max(gs.clip[0], bb[0]), max(gs.clip[1], bb[1]),
                                                     min(gs.clip[2], bb[2]), min(gs.clip[3], bb[3])]
                pg.clips += 1
            if pts and op != "n":
                bb = path_bbox(pts)
                kind = PAINT[op]
                filled = kind in ("f", "f*", "B", "B*", "b", "b*")
                stroked = kind in ("S", "s", "B", "B*", "b", "b*")
                for st in axis_strokes(path, stroked):
                    pg.strokes_total += 1
                    if len(pg.strokes) < MAX_STROKES:
                        pg.strokes.append([st[0]] + [round(v, 9) for v in st[1:4]] +
                                          [round(gs.width * scale_of(gs.ctm), 4) if stroked else None, st[4]])
                segops0 = [s for s, _ in path]
                if stroked and not filled and bb[2] - bb[0] < 1e-6 and bb[3] - bb[1] < 1e-6 and "l" in segops0:
                    pg.drawing["zero_length_strokes"] += 1
                if filled and "c" not in segops0 and segops0.count("m") == 1 and segops0.count("l") in (11, 12):
                    vs = [ps[0] for s, ps in path if s in ("m", "l")]
                    if len(vs) == 13 and abs(vs[0][0] - vs[-1][0]) < 1e-6 and abs(vs[0][1] - vs[-1][1]) < 1e-6:
                        vs = vs[:-1]
                    if plus_like(vs):
                        pg.drawing["plus_outlines"] += 1
                mb = pg.mediabox
                if filled and mb and len(mb) == 4 and (bb[2] - bb[0]) >= 0.98 * abs(mb[2] - mb[0]) and \
                        (bb[3] - bb[1]) >= 0.98 * abs(mb[3] - mb[1]):
                    pg.drawing["page_background"] += 1
                cbb = path_bbox(content_pts) if content_pts else None
                # (the decimals and scale the position was written with: a
                # form's placement for a marker drawn as a form)
                if gs.place is not None:
                    pos_dec, pos_scale = gs.place
                    # (a form whose path is not drawn at its origin: the path's
                    # numbers carry the position too, and a whole-number cm is
                    # no rounding - Inkscape places each marker by
                    # "1 0 0 1 120 340 cm" and draws it at (0.123, -0.456):
                    # its decimals are the path's, not the cm's 0)
                    # (only a whole-number cm: matplotlib places its markers by a
                    # cm of 2 decimals and draws a triangle by its centroid, off
                    # its box's centre - the cm's decimals are its position's)
                    if path_dec and cbb is not None and pos_dec == 0 and max(path_dec) > 0:
                        off = max(abs(cbb[0] + cbb[2]), abs(cbb[1] + cbb[3])) / 2
                        if off > 10.0 ** -max(path_dec):
                            pos_dec, pos_scale = max(path_dec), scale_of(gs.ctm)
                else:
                    pos_dec, pos_scale = (max(path_dec) if path_dec else 0), scale_of(gs.ctm)
                cx, cy = (bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2
                clipped = bool(gs.clip) and not (gs.clip[0] - 0.01 <= cx <= gs.clip[2] + 0.01 and
                                                 gs.clip[1] - 0.01 <= cy <= gs.clip[3] + 0.01)
                segops = [s for s, _ in path]
                closed_path = "h" in segops or "re" in segops or op in ("s", "b", "b*")
                extra = {}
                # (a data line: a stroked open path of straight segments;
                # its vertices in page space)
                if stroked and not filled and not closed_path and "c" not in segops and \
                        sum(1 for s in segops if s in ("m", "l")) >= 2:
                    vs = [ps[0] for s, ps in path if s in ("m", "l")]
                    extra["verts"] = [[round(x, 9), round(y, 9)] for x, y in vs[:MAX_VERTS]]
                    extra["verts_total"] = len(vs)
                # (bars: axis-aligned rectangles, re or four straight sides;
                # a path of several (pgfplots fills all the bars of a plot as
                # one path) lists each in rects)
                if filled and "c" not in segops:
                    rects, ok_r = [], True
                    sub = []
                    for s_, ps in path + [("m", None)]:
                        if s_ in ("m", "re") and sub:
                            if sub[0][0] == "re":
                                rects.append(path_bbox(sub[0][1]))
                            else:
                                vs = [q[1][0] for q in sub if q[0] in ("m", "l")]
                                ring = vs + [vs[0]] if vs else []
                                if 4 <= len(vs) <= 5 and all(abs(a[0] - b[0]) < 1e-6 or abs(a[1] - b[1]) < 1e-6
                                                             for a, b in zip(ring, ring[1:])):
                                    rects.append(path_bbox(vs))
                                elif not (len(vs) == 1 and len(sub) == 1):   # (a lone moveto draws nothing)
                                    ok_r = False
                            sub = []
                        if ps is not None:
                            sub.append((s_, ps))
                    if ok_r and rects:
                        extra["axis_rect"] = len(rects) == 1
                        if len(rects) > 1:
                            extra["rects"] = [[round(v, 9) for v in r] for r in rects[:200]]
                pg.paints.append(dict(extra,
                    index=pg.index, op=op, filled=filled, stroked=stroked,
                    box=[round(v, 6) for v in bb],
                    centre=[(bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2],
                    content_centre=[(cbb[0] + cbb[2]) / 2, (cbb[1] + cbb[3]) / 2] if cbb else None,
                    ctm=[round(v, 9) for v in gs.ctm],
                    scale=pos_scale, clipped_away=clipped,
                    segs=sum(1 for s, _ in path if s != "h"),
                    subpaths=sum(1 for s, _ in path if s in ("m", "re")),
                    curves=sum(1 for s, _ in path if s == "c"),
                    closed=any(s in ("h", "re") for s, _ in path) or op in ("s", "b", "b*"),
                    sig=signature(path, bb),
                    fill=hexcol(gs.fill) if filled else None,
                    stroke=hexcol(gs.stroke) if stroked else None,
                    fill_alpha=gs.fill_alpha, stroke_alpha=gs.stroke_alpha,
                    width=round(gs.width * scale_of(gs.ctm), 4) if stroked else None,
                    cap=gs.cap if stroked else None, join=gs.join if stroked else None,
                    dash=gs.dash if stroked else None,
                    clip=[round(v, 3) for v in gs.clip] if gs.clip else None,
                    form=form_name, marked="/".join(mc_stack),
                    decimals=pos_dec, path_decimals=max(path_dec) if path_dec else 0))
            path, content_pts, path_dec = [], [], []
            pending_clip = False
        elif op == "BT":
            text_m = line_m = ID
            tm_run = 0
        elif op == "Tf" and len(operands) == 2:
            gs.font = str(operands[0])
            gs.size = n[1]
            pg.font_res[gs.font] += 1
        elif op == "Tr" and n:
            gs.render = int(n[0])
        elif op == "TL" and n:
            tl = n[0]
        elif op == "Tm" and len(n) == 6:
            text_m = line_m = tuple(n)
            tm_fresh = True
        elif op in ("Td", "TD") and len(n) == 2:
            if op == "TD":
                tl = -n[1]
            line_m = mul((1, 0, 0, 1, n[0], n[1]), line_m)
            text_m = line_m
        elif op == "T*":
            line_m = mul((1, 0, 0, 1, 0, -tl), line_m)
            text_m = line_m
        elif op in ("Tj", "TJ", "'", '"'):
            if op in ("'", '"'):
                line_m = mul((1, 0, 0, 1, 0, -tl), line_m)
                text_m = line_m
            m = mul(text_m, gs.ctm)
            x, y = apply(m, 0, 0)
            try:
                if op == "TJ":
                    s = b"".join(bytes(o) for o in operands[0] if isinstance(o, pikepdf.String))
                else:
                    s = bytes(operands[-1])
            except Exception:
                s = b""
            fontname = gs.font
            base = ""
            two_byte = False
            truetype = False
            simple_tu = True
            try:
                fo = resources.Font[fontname]
                base = str(fo.get("/BaseFont", ""))
                two_byte = str(fo.get("/Subtype", "")) == "/Type0"
                truetype = str(fo.get("/Subtype", "")) == "/TrueType"
                simple_tu = "/ToUnicode" in fo
            except Exception:
                pass
            nglyphs = len(s) // (2 if two_byte else 1)
            # (a run of three single glyphs or more, each placed by a Tm of
            # its own, in one BT: a label of one digit placed by its Tm is
            # no such run - base R's "4", "6")
            if tm_fresh and nglyphs == 1:
                tm_run += 1
                if tm_run == 3:
                    pg.drawing["glyph_per_tm"] += 1
            elif nglyphs:
                tm_run = 0
            tm_fresh = False
            if op == "TJ":
                try:
                    strs = [bytes(o) for o in operands[0] if isinstance(o, pikepdf.String)]
                except Exception:
                    strs = []
                # (three strings or more: two are a kerned pair)
                if len(strs) >= 3 and all(len(b) == (2 if two_byte else 1) for b in strs):
                    pg.drawing["tj_single_glyphs"] += 1
            # (a simple TrueType font: Type 3 encodings use low codes as names)
            if truetype and any(b < 32 for b in s):
                pg.drawing["control_codes"] += 1
                if not simple_tu:
                    pg.drawing["control_codes_no_tounicode"] += 1
            pg.glyphs.append(dict(index=pg.index, font=fontname, base=re.sub(r"^/([A-Z]{6}\+)?", "", base),
                                  size=round(gs.size * scale_of(m), 3), at=[x, y], bytes=len(s),
                                  text=s[:40].decode("latin-1"), render=gs.render, form=form_name,
                                  fill=hexcol(gs.fill), marked="/".join(mc_stack)))
        elif op in ("BMC", "BDC"):
            tag = str(operands[0]) if operands else "?"
            mc_stack = mc_stack + [tag]
            pg.marked[tag] += 1
        elif op == "EMC":
            mc_stack = mc_stack[:-1]
        elif op == "Do" and operands:
            name = str(operands[0])
            try:
                xo = resources.XObject[name]
            except Exception:
                continue
            sub = str(xo.get("/Subtype", ""))
            if sub == "/Form" and GLYPH_FORM_RE.match(name):
                pg.drawing["glyph_forms"] += 1
            if sub == "/Form" and pg.depth < 12:
                pg.forms[name] += 1
                if name not in pg.form_p2c:
                    try:
                        pg.form_p2c[name] = p2c_decimals(xo.read_bytes())
                    except Exception:
                        pg.form_p2c[name] = None
                g2 = gs.copy()
                if gs.place is None:
                    g2.place = (gs.cm_dec if gs.cm_dec is not None else 0, gs.cm_scale)
                if "/Matrix" in xo:
                    g2.ctm = mul(tuple(fnum(v) for v in xo.Matrix), gs.ctm)
                res2 = xo.get("/Resources", resources)
                pg.depth += 1
                walk(doc, pg, xo, res2, g2, mc_stack, name, raw_text)
                pg.depth -= 1
            elif sub == "/Image":
                pg.images.append(dict(index=pg.index, name=name, box=path_bbox(
                    [apply(gs.ctm, x, y) for x, y in ((0, 0), (1, 0), (0, 1), (1, 1))]),
                    width=int(xo.get("/Width", 0)), height=int(xo.get("/Height", 0))))


def file_features(pdf, path):
    f = {}
    info = {}
    try:
        for k, v in pdf.docinfo.items():
            try:
                info[str(k)[1:]] = str(v)
            except Exception:
                pass
    except Exception:
        pass
    f["info"] = info
    xmp = {}
    try:
        meta = pdf.open_metadata()
        for k in ("pdf:Producer", "xmp:CreatorTool", "dc:format"):
            if k in meta:
                xmp[k] = str(meta[k])
    except Exception:
        pass
    f["xmp"] = xmp
    f["pdf_version"] = pdf.pdf_version
    f["objects"] = len(pdf.objects)
    try:
        f["linearized"] = bool(pdf.is_linearized)
    except Exception:
        f["linearized"] = None
    with open(path, "rb") as fh:
        raw = fh.read()
    f["object_streams"] = b"/ObjStm" in raw
    f["xref_stream"] = b"/XRef" in raw
    f["bytes"] = len(raw)
    f["has_id"] = "/ID" in pdf.trailer
    head = raw[:64].split(b"\n")
    f["binary_comment"] = len(head) > 1 and head[1][:1] == b"%"
    fonts = set()
    for page in pdf.pages:
        try:
            for name, font in page.Resources.get("/Font", {}).items():
                fonts.add((re.sub(r"^/([A-Z]{6}\+)?", "", str(font.get("/BaseFont", ""))),
                           str(font.get("/Subtype", ""))[1:], bool(re.match(r"^/[A-Z]{6}\+", str(font.get("/BaseFont", ""))))))
        except Exception:
            pass
    f["fonts"] = sorted([dict(name=a, type=b, subset=c) for a, b, c in fonts], key=lambda d: d["name"])
    return f


def measure(path):
    pdf = pikepdf.open(path)
    out = {"file": path, "extractor_version": EXTRACTOR_VERSION, "features": file_features(pdf, path), "pages": []}
    for pno, page in enumerate(pdf.pages, 1):
        pg = Page(page, pno)
        mb = [fnum(v) for v in page.MediaBox]
        raw_text = []
        gs = GState()
        res = page.get("/Resources", pikepdf.Dictionary())
        walk(pdf, pg, page, res, gs, [], None, raw_text)
        xo_names = []
        try:
            xo_names = sorted(str(k) for k in res.get("/XObject", {}).keys())
        except Exception:
            pass
        gs_names = []
        try:
            gs_names = sorted(str(k) for k in res.get("/ExtGState", {}).keys())
        except Exception:
            pass
        out["pages"].append(dict(
            page=pno, mediabox=mb, rotate=int(page.get("/Rotate", 0)),
            paints=pg.paints, glyphs=pg.glyphs, images=pg.images, strokes=pg.strokes, strokes_total=pg.strokes_total,
            decimals=dict((str(k), v) for k, v in sorted(pg.dec.items())),
            decimals_by_kind={k: dict((str(d), n) for d, n in sorted(c.items()))
                              for k, c in sorted(pg.dec_kind.items()) if c},
            p2c_decimals=p2c_decimals(stream_bytes(page.obj)),
            form_p2c_decimals=dict(sorted(pg.form_p2c.items())),
            trailing_zero=pg.trailing_zero, no_leading_zero=pg.no_leading_zero,
            ops=dict(pg.ops.most_common()), bigrams=dict(pg.bigrams.most_common(40)),
            marked=dict(pg.marked), forms_drawn=dict(pg.forms), clips=pg.clips,
            drawing=dict(sorted(pg.drawing.items())),
            xobject_names=xo_names, extgstate_names=gs_names,
            font_resources=sorted(pg.font_res), errors=raw_text))
    return out


if __name__ == "__main__":
    data = measure(sys.argv[1])
    with open(sys.argv[2], "w", encoding="utf-8") as f:
        json.dump(data, f, separators=(",", ":"))
