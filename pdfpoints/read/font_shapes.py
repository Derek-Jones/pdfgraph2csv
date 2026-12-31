"""Characters told by the shapes of their glyphs: fonts whose codes and
glyph names say nothing (read.fonts)."""

from __future__ import annotations

import io
import re
from collections.abc import Iterable
from typing import Any

from pdfminer.pdftypes import PDFStream, resolve1

from ..geometry import exact_sum
from ..scope import PageCache
from ..untrusted import tolerate
from .glyphnames import to_unicode

# a PDF font dictionary: PDF names -> PDF objects (pdfminer's reading)
FontSpec = dict[str, Any]


CURVE_STEPS = 8   # a curve of a glyph outline flattened into 8 lines (stress-mpl-wkhtml-no-tounicode's digits read by shape)


def glyphs_of_cids(font: dict[str, Any]) -> dict[int, int] | None:
    """{character: glyph} of a CID font's CIDToGIDMap, or None."""
    m = resolve1(font.get("CIDToGIDMap"))
    if not isinstance(m, PDFStream):
        return None
    raw = m.get_data()
    return {k // 2: (raw[k] << 8) | raw[k + 1] for k in range(0, len(raw) - 1, 2)}


def cid_outlines(spec: FontSpec) -> tuple[dict[int, list[list[tuple[float, float]]]], dict[int, int] | None] | None:
    """({glyph id: contours in 1/1000 em}, CID -> glyph id or None for
    the identity) of a Type 0 font's embedded TrueType (FontFile2) or CFF
    (FontFile3) program; None if there is none or fontTools cannot read
    it (FontInfo.glyph_outline)."""
    try:
        from fontTools.pens.basePen import BasePen
        spec = resolve1(spec) if spec else {}
        dfs = resolve1(spec.get("DescendantFonts")) if isinstance(spec, dict) else None
        d = resolve1(dfs[0]) if isinstance(dfs, list) and dfs else None
        if not isinstance(d, dict):
            return None
        fd = resolve1(d.get("FontDescriptor")) or {}
        cid_to_gid = glyphs_of_cids(d)

        class Flat(BasePen):  # type: ignore[misc,no-any-unimported]
            def __init__(self, glyphset: Any, k: float) -> None:
                super().__init__(glyphset)
                self.k = k
                self.out: list[list[tuple[float, float]]] = []

            def _moveTo(self, pt: tuple[float, float]) -> None:
                self.out.append([(pt[0] * self.k, pt[1] * self.k)])

            def _lineTo(self, pt: tuple[float, float]) -> None:
                self.out[-1].append((pt[0] * self.k, pt[1] * self.k))

            def _curveToOne(self, p1: tuple[float, float], p2: tuple[float, float], p3: tuple[float, float]) -> None:
                p0 = self._getCurrentPoint()
                for i in range(1, CURVE_STEPS + 1):
                    t = i / CURVE_STEPS
                    u = 1 - t
                    x = u * u * u * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t * t * t * p3[0]
                    y = u * u * u * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t * t * t * p3[1]
                    self.out[-1].append((x * self.k, y * self.k))

            def _closePath(self) -> None:
                pass

        st = resolve1(fd.get("FontFile2"))
        out: dict[int, list[list[tuple[float, float]]]] = {}
        if isinstance(st, PDFStream):
            from fontTools.ttLib import TTFont
            tt = TTFont(io.BytesIO(st.get_data()))
            gs = tt.getGlyphSet()
            k = 1000.0 / tt["head"].unitsPerEm
            for gid, name in enumerate(tt.getGlyphOrder()):
                pen = Flat(gs, k)
                gs[name].draw(pen)
                out[gid] = [c for c in pen.out if len(c) >= 3]
            return out, cid_to_gid
        st = resolve1(fd.get("FontFile3"))
        if isinstance(st, PDFStream):
            from fontTools.cffLib import CFFFontSet
            cff = CFFFontSet()
            cff.decompile(io.BytesIO(st.get_data()), None)
            top = cff[cff.fontNames[0]]
            cs = top.CharStrings
            for gid, name in enumerate(top.getGlyphOrder()):
                pen = Flat(None, 1.0)
                cs[name].draw(pen)
                out[gid] = [c for c in pen.out if len(c) >= 3]
            if cid_to_gid is None and hasattr(top, "ROS"):
                # (a CID-keyed program: its charset gives each glyph's CID -
                # LuaTeX's subsets of Latin Modern, pdf-stress seed 20's
                # 496980ddb5e8 without its ToUnicode maps)
                cid_to_gid = {int(name[3:]): gid for gid, name in enumerate(top.getGlyphOrder())
                              if name.startswith("cid") and name[3:].isdecimal()}
            return out, cid_to_gid
    except Exception as fault:  # noqa: BLE001 - no program, or one fontTools cannot read
        tolerate(fault, "read.font_shapes.cid_outlines")
        return None
    return None


def simple_tt_outlines(spec: FontSpec) -> tuple[dict[int, list[list[tuple[float, float]]]], dict[int, int]] | None:
    """({glyph id: contours in 1/1000 em}, code -> glyph id) of a simple
    TrueType font's embedded program (FontFile2), its codes mapped by the
    program's own cmap - Macintosh Roman (1, 0), else Windows symbol (3, 0)
    at the code or 0xF000 plus it, as viewers draw a symbolic subset
    (LibreOffice's NotoSans subsets renumbered from 1, WinAnsi claimed, no
    ToUnicode: pdf-stress bundle of 2026-12-18, seed 17, 85938bdbe3f5 drew
    its numbers but none could be read); None if there is none or
    fontTools cannot read it."""
    try:
        spec = resolve1(spec) if spec else {}
        fd = resolve1(spec.get("FontDescriptor")) if isinstance(spec, dict) else None
        st = resolve1(fd.get("FontFile2")) if isinstance(fd, dict) else None
        if not isinstance(st, PDFStream):
            return None
        from fontTools.ttLib import TTFont
        tt = TTFont(io.BytesIO(st.get_data()))
        order = tt.getGlyphOrder()
        gid_of = {n: i for i, n in enumerate(order)}
        codes: dict[int, int] = {}
        for pid, eid in ((1, 0), (3, 0)):
            t = tt["cmap"].getcmap(pid, eid) if "cmap" in tt else None
            if t is None:
                continue
            for c, name in t.cmap.items():
                code = c - 0xF000 if pid == 3 and 0xF000 <= c <= 0xF0FF else c
                if 0 <= code <= 255 and name in gid_of:
                    codes.setdefault(code, gid_of[name])
        if not codes:
            return None
        table = cid_outlines({"DescendantFonts": [{"FontDescriptor": fd}]})
        return (table[0], codes) if table is not None else None
    except Exception as fault:  # noqa: BLE001 - no program, or one fontTools cannot read
        tolerate(fault, "read.font_shapes.simple_tt_outlines")
        return None


def controls(u: str) -> bool:
    """Does the text hold control characters?"""
    return any(ord(ch) < 0x20 or 0x7F <= ord(ch) < 0xA0 for ch in u)


# Glyphs known by outline.  Some producers rename the glyphs of a subset
# ("s0" ... "s9" in PostScript copies of TrueType fonts, "Helvetica+T42"),
# leaving no character name; the same glyphs drawn under their real names
# ("five") are usually in the same font program, or in another subset of
# the same font on the page.  The interpreter registers the fonts of every
# resource dictionary it meets (register_fonts), so that a subset met
# before its sibling can still use it.
# (page caches: emptied as each page ends, with pdfminer's fonts)
_SIBLINGS: PageCache[str, list[FontSpec]] = PageCache()     # base name without the subset prefix -> [font spec]
_OUTLINES: PageCache[int, dict[str, Any]] = PageCache()     # id(font spec) -> {glyph name: (ops, coords, width)}


def name_text(v: object) -> str:
    """A pdf name's text, "" for anything else: pdfminer leaves a name that
    is not UTF-8 as bytes (2600821.2600841's "MS Gothic", in Shift-JIS)."""
    name = getattr(resolve1(v), "name", None)
    return name.decode("latin-1") if isinstance(name, bytes) else name if isinstance(name, str) else ""


def _family(base: str) -> str:
    return base[7:] if len(base) > 7 and base[6] == "+" else base


def register_fonts(specs: Iterable[Any]) -> None:
    """Note font specs (dicts) met in a resource dictionary."""
    for spec in specs:
        spec = resolve1(spec)
        if not isinstance(spec, dict):
            continue
        base = name_text(spec.get("BaseFont"))
        if base:
            fam = _SIBLINGS.setdefault(_family(base), [])
            if all(o is not spec for o in fam):
                fam.append(spec)


def _outlines(spec: FontSpec) -> dict[str, Any]:
    """{glyph name: (drawing ops, coordinates, advance)} of a simple font's
    embedded CFF (FontFile3) or TrueType (FontFile2) program, or {}."""
    key = id(spec)
    if key in _OUTLINES:
        return _OUTLINES[key]
    out = {}
    try:
        from fontTools.pens.recordingPen import RecordingPen
        fd = resolve1(spec.get("FontDescriptor")) or {}
        st = resolve1(fd.get("FontFile3"))
        if isinstance(st, PDFStream):
            from fontTools.cffLib import CFFFontSet
            cff = CFFFontSet()
            cff.decompile(io.BytesIO(st.get_data()), None)
            cs = cff[cff.fontNames[0]].CharStrings
            for name in cs.keys():   # (a fontTools CharStrings: iterating it gives no names)  # noqa: SIM118
                pen = RecordingPen()
                cs[name].draw(pen)
                out[name] = (tuple(op for op, _ in pen.value),
                             tuple(v for _, pts in pen.value for q in pts for v in q),
                             getattr(cs[name], "width", 0) or 0)
        else:
            st = resolve1(fd.get("FontFile2"))
            if isinstance(st, PDFStream):
                from fontTools.ttLib import TTFont
                tt = TTFont(io.BytesIO(st.get_data()))
                gs = tt.getGlyphSet()
                for name in tt.getGlyphOrder():
                    pen = RecordingPen()
                    gs[name].draw(pen)
                    out[name] = (tuple(op for op, _ in pen.value),
                                 tuple(v for _, pts in pen.value for q in pts for v in q),
                                 tt["hmtx"][name][0])
    except Exception as fault:  # noqa: BLE001 - no program, or one fontTools cannot read
        tolerate(fault, "read.font_shapes._outlines")
        out = {}
    _OUTLINES[key] = out
    return out


_PLUS_CORNERS = 12        # a plus sign: one outline of 12 corners
_MINUS_ASPECT_MIN = 2.5   # a minus sign: one rectangle 2.5 times as wide as tall or more
_PLUS_TURN_FRAC = 0.05    # a plus sign turned a quarter onto itself within 5% of its size


def shape_char(spec: FontSpec, cid: int) -> str:
    """The character a glyph of a CID-keyed CFF font draws, known by its
    outline alone (_shape_of).  For a composite font whose ToUnicode map
    gives a private-use code (XeTeX: the "+" of matplotlib's offset
    "+1e6" in the user's matplotlib-pgfxelatex-sigdigits)."""
    try:
        desc = resolve1(spec.get("DescendantFonts"))
        d = resolve1(desc[0]) if isinstance(desc, list) and desc else None
        if not isinstance(d, dict):
            return ""
        got = _outlines(d).get(f"cid{cid:05d}")
    except Exception as fault:  # noqa: BLE001 - malformed PDF data can raise anything
        tolerate(fault, "read.font_shapes.shape_char")
        return ""
    if not got:
        return ""
    ops, coords, _width = got
    if any(op not in ("moveTo", "lineTo", "closePath") for op in ops) or ops.count("moveTo") != 1:
        return ""
    return _shape_of([(coords[k], coords[k + 1]) for k in range(0, len(coords), 2)])


T3_NUM = rb"[-+]?(?:\d+\.?\d*|\.\d+)"


def type3_operators(spec: Any, name: Any) -> list[tuple[bytes, bytes]]:
    """The numbers and operators, one of each pair empty, that draw a
    character of a Type 3 font, after its width; none when it has no
    procedure."""
    st = resolve1((resolve1(spec.get("CharProcs")) or {}).get(name))
    if not isinstance(st, PDFStream):
        return []
    data = st.get_data()
    d = re.search(rb"(?<![A-Za-z])d[01](?![A-Za-z])", data)
    return re.findall(rb"(" + T3_NUM + rb")|([A-Za-z*]+)", data[d.end() if d else 0:])


def type3_shape_char(spec: FontSpec, name: Any) -> str:
    """The character Type 3 glyph `name` draws, known by its procedure's
    outline alone (_shape_of): one path of m, l and h, filled.  For a
    Type 3 font whose ToUnicode map gives a private-use code (Chrome: the
    "+" of matplotlib's offset "+1e6" in the user's
    matplotlib-svgtext-chrome-sigdigits, glyph g601)."""
    try:
        toks = type3_operators(spec, name)
    except Exception as fault:  # noqa: BLE001 - malformed PDF data can raise anything
        tolerate(fault, "read.font_shapes.type3_shape_char")
        return ""
    # (cairo's copies - pdftocairo - wrap each glyph in q ... Q, end it with
    # a bare move before the fill and draw a bar with re)
    subs: list[list[tuple[float, float]]] = []
    nums: list[float] = []
    for num, op in toks:
        if num:
            nums.append(float(num))
            continue
        if op == b"m" and len(nums) == 2:
            subs.append([(nums[0], nums[1])])
        elif op == b"l" and len(nums) == 2 and subs:
            subs[-1].append((nums[0], nums[1]))
        elif op == b"re" and len(nums) == 4:
            x, y, w, h = nums
            subs.append([(x, y), (x + w, y), (x + w, y + h), (x, y + h)])
        elif op not in (b"h", b"f", b"f*", b"F", b"q", b"Q") or nums:
            return ""
        nums = []
    drawn = [sp for sp in subs if len(sp) > 1]
    return _shape_of(drawn[0]) if len(drawn) == 1 else ""


def _shape_of(pts: list[tuple[float, float]]) -> str:
    """The character one closed outline of lines draws: "+" (12 corners,
    every edge level or upright, the same turned a quarter), "-" (one
    rectangle much wider than tall); "" for any other."""
    if len(pts) > 1 and pts[-1] == pts[0]:
        pts = pts[:-1]
    if len(pts) < 4:
        return ""
    xs, ys = [q[0] for q in pts], [q[1] for q in pts]
    w, h = max(xs) - min(xs), max(ys) - min(ys)
    if w <= 0 or h <= 0:
        return ""
    if not all(a[0] == b[0] or a[1] == b[1] for a, b in zip(pts, pts[1:] + pts[:1])):
        return ""
    if len(pts) == 4 and w >= _MINUS_ASPECT_MIN * h:
        return "-"
    if len(pts) == _PLUS_CORNERS and abs(w - h) <= _PLUS_TURN_FRAC * max(w, h):
        # (the same turned a quarter, within 5% of its size: Inter's
        # upright stem is 169 units, its level one 159)
        cx, cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
        tol = _PLUS_TURN_FRAC * max(w, h)
        if all(min(abs(cx - (y - cy) - u) + abs(cy + (x - cx) - v) for u, v in pts) <= tol for x, y in pts):
            return "+"
    return ""


def outline_twin(spec: FontSpec, base: str, name: str) -> str:
    """The character of glyph `name` (a name that is no character name) of
    the font `spec`: a blank glyph with an advance is a space; otherwise
    the character of the one named glyph, in this font or a sibling subset,
    drawn with the same operations at coordinates within 2 units (subsets
    re-encoded with rounding).  "" if none or several characters fit."""
    mine = _outlines(spec).get(name)
    if mine is None:
        return ""
    ops, coords, width = mine
    if not ops:
        return " " if width > 0 else ""
    found = set()
    for other in [spec] + [o for o in _SIBLINGS.get(_family(base), ()) if o is not spec]:
        for gname, (o_ops, o_coords, _) in _outlines(other).items():
            if o_ops != ops or len(o_coords) != len(coords):
                continue
            u = to_unicode(gname.split(".")[0])
            if not u or controls(u) or len(u) != 1:
                continue
            if all(abs(a - b) <= 2 for a, b in zip(coords, o_coords)):
                found.add(u)
        if found:
            break                      # (the font's own glyphs first)
    return found.pop() if len(found) == 1 else ""


# standard Latin ligatures, as lost by producers that cannot name them
_LIGATURE_SEQS = ("ff", "fi", "fl", "ffi", "ffl", "ft", "fft", "fj", "fb", "fh", "fk",
                  "tt", "ti", "tf", "tz", "st", "ct")


_LIGATURE_TOL = 0.02      # a ligature's outline matches within 2% of the em
_LIGATURE_ADVANCE = 0.03  # its advance the sum of its letters' within 3%


def ligature_of(c: int, glyphs: dict[int, dict[str, Any]], umap: Any) -> str:
    """The letters of the ligature glyph of code c, from the font's other
    glyphs: a ligature starts where its first letter starts (same left
    edge), spans the letters' heights and is about as wide as they are
    together (within 3%; letters are drawn closer in a ligature).  "" unless
    exactly one standard ligature fits."""
    g = glyphs.get(c)
    if g is None or g["contours"] == 0:
        return ""
    letters: dict[str, dict[str, Any]] = {}
    for k, v in umap.cid2unichr.items():
        if k != c and len(v) == 1 and k in glyphs and glyphs[k]["contours"] != 0:
            letters.setdefault(v, glyphs[k])
    tol = _LIGATURE_TOL * g["upem"]
    fits = []
    for seq in _LIGATURE_SEQS:
        found = [letters.get(ch) for ch in seq]
        ms = [m for m in found if m is not None]
        if len(ms) < len(found):
            continue
        if abs(g["xmin"] - ms[0]["xmin"]) <= tol and \
                abs(g["ymax"] - max(m["ymax"] for m in ms)) <= tol and \
                abs(g["ymin"] - min(m["ymin"] for m in ms)) <= tol and \
                abs(g["advance"] - exact_sum(m["advance"] for m in ms)) <= _LIGATURE_ADVANCE * g["advance"]:
            fits.append(seq)
    return fits[0] if len(fits) == 1 else ""


def outline_ligature(spec: FontSpec, name: str) -> str:
    """The letters of glyph `name` (a made-up name, no character, no
    ToUnicode entry) when its outline is a standard ligature of the font's
    own named letters: the same tests as ligature_of, on the outlines of the
    embedded CFF or TrueType program (argumentative_theory-predictions_
    evidence-007: Office's Calibri subset encodes its "ti" ligature as
    /g415 with no ToUnicode entry - "Lie detec?on", "Forecas?ng").  ""
    unless exactly one ligature fits."""
    outs = _outlines(spec)
    mine = outs.get(name)
    if mine is None or not mine[0]:
        return ""

    def metrics(o: Any) -> dict[str, Any] | None:
        coords = o[1]
        if not o[0] or len(coords) < 2:
            return None
        xs, ys = coords[0::2], coords[1::2]
        return {"contours": 1, "advance": o[2], "upem": 1000,
                "xmin": min(xs), "ymin": min(ys), "xmax": max(xs), "ymax": max(ys)}
    glyphs: dict[int, dict[str, Any]] = {}
    chars: dict[int, str] = {}
    for k, (gname, o) in enumerate(outs.items()):
        u = to_unicode(gname.split(".")[0])
        m = metrics(o)
        if m is not None and u and len(u) == 1 and not controls(u):
            glyphs[k + 1] = m
            chars[k + 1] = u
    me = metrics(mine)
    if me is None:
        return ""
    glyphs[0] = me

    class _Map:
        cid2unichr = chars
    return ligature_of(0, glyphs, _Map())
