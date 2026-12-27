"""rule_drawings.py: PDFs drawn to match one rule of pdfgraph2csv each,
for the rules no setting of the factors reaches (match_rules.py).

Each is written operator by operator (pikepdf; no plotting tool), after
the description of the rule it is aimed at, and varies with the random
numbers it is given: drawn a few times, a rule narrower than its
description still has a chance.  They are drawings to test the rules
with, not copies of what any program writes.
"""
from __future__ import annotations

import io
import math
import os
import random
import zlib
from typing import Any, Callable

import pikepdf

Tick = tuple[float, str]
Draw = Callable[["Canvas", random.Random], None]
FONTS = ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/TTF/DejaVuSans.ttf",
         "/usr/share/fonts/dejavu/DejaVuSans.ttf")
BLUE, GREY, LIGHT, BLACK, RED = (0.12, 0.47, 0.71), (0.5, 0.5, 0.5), (0.92, 0.92, 0.92), (0, 0, 0), (0.84, 0.15, 0.16)
COLOURS = [BLUE, (1.0, 0.5, 0.05), (0.17, 0.63, 0.17), RED, (0.58, 0.4, 0.74)]


class Skip(Exception):
    """This machine cannot make the drawing (a font is missing)."""


def font_path() -> str:
    for p in FONTS:
        if os.path.exists(p):
            return p
    try:
        import matplotlib
    except ImportError:
        raise Skip("no DejaVuSans.ttf") from None
    return os.path.join(matplotlib.get_data_path(), "fonts", "ttf", "DejaVuSans.ttf")


class Canvas:
    """One page, 400 x 300 pt unless told otherwise."""

    def __init__(self, w: float = 400, h: float = 300) -> None:
        self.pdf = pikepdf.new()
        self.w, self.h, self.ops = w, h, [b""]
        helv = pikepdf.Dictionary(Type=pikepdf.Name.Font, Subtype=pikepdf.Name.Type1, BaseFont=pikepdf.Name.Helvetica,
                                  Encoding=pikepdf.Name.WinAnsiEncoding)
        self.res = pikepdf.Dictionary(Font=pikepdf.Dictionary(F1=helv), XObject=pikepdf.Dictionary(),
                                      ColorSpace=pikepdf.Dictionary())
        self._glyphs: Any = None
        self.code = str                        # (a font's codes for the characters written)

    def op(self, s: str) -> None:
        self.ops.append(s.encode("latin-1"))

    def save(self, path: str) -> None:
        self.pdf.add_blank_page(page_size=(self.w, self.h))
        page = self.pdf.pages[0]
        page.obj.Resources = self.res
        page.obj.Contents = self.pdf.make_stream(b"\n".join(self.ops))
        self.pdf.save(path)

    # ---- shapes
    def line(self, pts: list[tuple[float, float]], rgb: tuple[float, ...] = BLACK, lw: float = 0.8) -> None:
        self.op("{:.3f} {:.3f} {:.3f} RG {:g} w".format(*rgb, lw))
        self.op(" ".join(f"{x:.3f} {y:.3f} {'l' if i else 'm'}" for i, (x, y) in enumerate(pts)) + " S")

    def poly(self, pts: list[tuple[float, float]], fill: tuple[float, ...] | None = BLUE,
             stroke: tuple[float, ...] | None = None, lw: float = 0.6) -> None:
        if fill is not None:
            self.op("{:.3f} {:.3f} {:.3f} rg".format(*fill))
        if stroke is not None:
            self.op("{:.3f} {:.3f} {:.3f} RG {:g} w".format(*stroke, lw))
        self.op(" ".join(f"{x:.3f} {y:.3f} {'l' if i else 'm'}" for i, (x, y) in enumerate(pts)) + " h " +
                ("B" if fill is not None and stroke is not None else "f" if fill is not None else "S"))

    def box(self, x0: float, y0: float, x1: float, y1: float, fill: tuple[float, ...] | None = BLUE,
            stroke: tuple[float, ...] | None = None, lw: float = 0.6) -> None:
        self.poly([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], fill, stroke, lw)

    def circle(self, x: float, y: float, d: float, fill: tuple[float, ...] | None = BLUE,
               stroke: tuple[float, ...] | None = None) -> None:
        r, k = d / 2, 0.5523 * d / 2
        if fill is not None:
            self.op("{:.3f} {:.3f} {:.3f} rg".format(*fill))
        if stroke is not None:
            self.op("{:.3f} {:.3f} {:.3f} RG 0.8 w".format(*stroke))
        c = [f"{x + r:.3f} {y:.3f} m"]
        for (a, b, e, f, g, h) in ((r, k, k, r, 0, r), (-k, r, -r, k, -r, 0), (-r, -k, -k, -r, 0, -r), (k, -r, r, -k, r, 0)):
            c.append(f"{x + a:.3f} {y + b:.3f} {x + e:.3f} {y + f:.3f} {x + g:.3f} {y + h:.3f} c")
        self.op(" ".join(c) + (" h B" if fill is not None and stroke is not None else " h f" if fill is not None else " h S"))

    # ---- text
    @staticmethod
    def width(s: str, size: float) -> float:
        thin = {".": 0.278, ",": 0.278, " ": 0.278, "-": 0.333, "i": 0.222, "l": 0.222, "t": 0.278, "f": 0.278, "r": 0.333,
                ":": 0.278, "+": 0.584, "M": 0.833, "m": 0.833, "W": 0.944}
        return size * sum(thin.get(c, 0.667 if c.isupper() else 0.556) for c in s)

    def text(self, x: float, y: float, s: str, size: float = 8, at: str = "l", font: str = "F1", turn: int = 0) -> None:
        """`s` with its baseline at y, starting (l), centred (c) or ending
        (r) at x; turn 90: read upwards."""
        w = self.width(s, size) * {"l": 0.0, "c": 0.5, "r": 1.0}[at]
        a, b = (0, 1) if turn == 90 else (1, 0)
        body = self.code(s).replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        self.op(f"0 0 0 rg BT /{font} {size:g} Tf {a} {b} {-b} {a} {x - a * w:.3f} {y - b * w:.3f} Tm ({body}) Tj ET")

    def outlined(self, x: float, y: float, s: str, size: float = 8, at: str = "l") -> None:
        """The same as filled outlines, a path a letter (a dash too)."""
        from fontTools.pens.basePen import decomposeQuadraticSegment
        from fontTools.pens.recordingPen import DecomposingRecordingPen
        from fontTools.ttLib import TTFont
        if self._glyphs is None:
            tt = TTFont(font_path())
            self._glyphs = (tt.getGlyphSet(), tt.getBestCmap(), tt["head"].unitsPerEm)
        gs, cmap, em = self._glyphs
        k = size / em
        names = [cmap[ord(c)] for c in s]
        x -= k * sum(gs[n].width for n in names) * {"l": 0.0, "c": 0.5, "r": 1.0}[at]
        self.op("0 0 0 rg")
        for n in names:
            pen = DecomposingRecordingPen(gs)
            gs[n].draw(pen)
            out, last = [], (0.0, 0.0)

            def p(q: tuple[float, float], x: float = x) -> str:
                return f"{x + k * q[0]:.3f} {y + k * q[1]:.3f}"
            for what, args in pen.value:
                if what in ("moveTo", "lineTo"):
                    out.append(p(args[0]) + (" m" if what == "moveTo" else " l"))
                    last = args[0]
                elif what == "qCurveTo":
                    for c1, end in decomposeQuadraticSegment(args):
                        a = tuple(u + 2 / 3 * (v - u) for u, v in zip(last, c1))
                        b = tuple(u + 2 / 3 * (v - u) for u, v in zip(end, c1))
                        out.append(f"{p(a)} {p(b)} {p(end)} c")
                        last = end
                elif what == "closePath":
                    out.append("h")
            if out:
                self.op(" ".join(out) + " f")
            x += k * gs[n].width

    # ---- axes
    def axes(self, x0: float, y0: float, x1: float, y1: float, xt: list[Tick], yt: list[Tick], size: float = 8,
             frame: bool = True, outlined: bool = False, tick: float = 3.5) -> None:
        """A plot's frame (or its left side and foot), ticks and labels."""
        put = self.outlined if outlined else self.text
        if frame:
            self.box(x0, y0, x1, y1, None, BLACK, 0.8)
        else:
            self.line([(x0, y1), (x0, y0), (x1, y0)])
        for x, s in xt:
            self.line([(x, y0), (x, y0 - tick)])
            put(x, y0 - tick - 1.2 * size, s, size, "c")
        for y, s in yt:
            self.line([(x0, y), (x0 - tick, y)])
            put(x0 - tick - 2, y - 0.35 * size, s, size, "r")


def scale(lo: float, hi: float, values: list[float], a: float, b: float, form: str = "g") -> list[Tick]:
    """Ticks for `values` on an axis reading lo at a and hi at b."""
    return [(a + (v - lo) / (hi - lo) * (b - a), format(v, form)) for v in values]


def _plain(c: Canvas, x0: float = 50, y0: float = 50, x1: float = 350, y1: float = 260, **k: Any) -> None:
    c.axes(x0, y0, x1, y1, scale(0, 10, [0, 2, 4, 6, 8, 10], x0, x1), scale(0, 50, [0, 10, 20, 30, 40, 50], y0, y1), **k)


def _points(c: Canvas, r: random.Random, x0: float = 50, y0: float = 50, x1: float = 350, y1: float = 260, n: int = 12) -> None:
    for i in range(n):
        c.circle(x0 + (i + 0.7) * (x1 - x0) / (n + 0.6), y0 + r.uniform(0.1, 0.9) * (y1 - y0), 5)


# ------------------------------------------------------------- the drawings
def _days(c: Canvas, r: random.Random, candle: bool) -> None:
    _plain(c)
    n = r.randint(32, 45)          # (the axis's own ticks are uprights too: days are to be 80% of them)
    y = r.uniform(120, 180)
    step = 280 / n
    for i in range(n):
        x = 62 + i * step
        close = min(235.0, max(75.0, y + r.uniform(-14, 14)))
        lo, hi = min(y, close) - r.uniform(3, 9), max(y, close) + r.uniform(3, 9)
        if candle:
            c.line([(x, lo), (x, hi)])
            c.box(x - 0.3 * step, min(y, close), x + 0.3 * step, max(y, close) + 1.5, RED if close < y else COLOURS[2])
        else:
            c.line([(x, lo), (x, hi)])
            c.line([(x - 0.3 * step, y), (x, y)])
            c.line([(x, close), (x + 0.3 * step, close)])
        y = close


def size_legend(c: Canvas, r: random.Random) -> None:
    _plain(c, x1=290)
    for i in range(14):
        c.circle(62 + 16 * i, r.uniform(75, 235), r.choice([3, 5, 8, 12]))
    for k, (d, s) in enumerate(((3, "10"), (5, "100"), (8, "1000"), (12, "10000"))):
        c.circle(315, 220 - 18 * k, d)
        c.text(327, 217.2 - 18 * k, s)


def rounded_bars(c: Canvas, r: random.Random) -> None:
    names = ["Ant", "Bee", "Cat", "Dog", "Eel"]
    c.axes(50, 50, 350, 260, [(80 + 60 * i, s) for i, s in enumerate(names)], scale(0, 50, [0, 10, 20, 30, 40, 50], 50, 260))
    rad, n = r.uniform(4, 8), r.randint(4, 8)
    for i in range(5):
        x0, x1, y1 = 62 + 60 * i, 98 + 60 * i, r.uniform(110, 240)
        turn = [math.pi / 2 * k / n for k in range(n + 1)]
        c.poly([(x0, 50.4), (x1, 50.4)] + [(x1 - rad + rad * math.cos(a), y1 - rad + rad * math.sin(a)) for a in turn] +
               [(x0 + rad - rad * math.sin(a), y1 - rad + rad * math.cos(a)) for a in turn])


def _subset(chars: str) -> tuple[bytes, dict[str, int], dict[str, int]]:
    """DejaVu Sans with these characters only, its glyph numbers kept:
    (the font, {character: glyph}, {character: width})."""
    from fontTools import subset
    from fontTools.ttLib import TTFont
    o = subset.Options()
    o.retain_gids = True
    o.notdef_outline = True
    o.drop_tables += ["FFTM"]
    tt = TTFont(font_path())
    em = tt["head"].unitsPerEm
    cmap = tt.getBestCmap()
    gid = {ch: tt.getGlyphID(cmap[ord(ch)]) for ch in chars}
    wid = {ch: round(1000 * tt["hmtx"][cmap[ord(ch)]][0] / em) for ch in chars}
    s = subset.Subsetter(o)
    s.populate(text=chars)
    s.subset(tt)
    buf = io.BytesIO()
    tt.save(buf)
    return buf.getvalue(), gid, wid


def embedded_cmap(c: Canvas, r: random.Random) -> None:
    N, D = pikepdf.Name, pikepdf.Dictionary
    chars = "0123456789"
    data, gid, wid = _subset(chars)
    ranges = "\n".join(f"<{ord(ch):02X}> <{ord(ch):02X}> {gid[ch]}" for ch in chars)
    head = "/CIDInit /ProcSet findresource begin 12 dict begin begincmap /CMapType {} def\n1 begincodespacerange <00> <FF> endcodespacerange\n"
    enc = c.pdf.make_stream((head.format(1) + f"{len(chars)} begincidrange\n{ranges}\nendcidrange endcmap end end").encode(),
                            Type=N.CMap, CMapName=N("/OneByte"),
                            CIDSystemInfo=D(Registry=pikepdf.String("Adobe"), Ordering=pikepdf.String("Identity"), Supplement=0))
    uni = "\n".join(f"<{ord(ch):02X}> <{ord(ch):04X}>" for ch in chars)
    tou = c.pdf.make_stream((head.format(2) + f"{len(chars)} beginbfchar\n{uni}\nendbfchar endcmap end end").encode())
    desc = D(Type=N.FontDescriptor, FontName=N("/ABCDEF+DejaVuSans"), Flags=4, FontBBox=[-1021, -463, 1793, 1232],
             ItalicAngle=0, Ascent=928, Descent=-236, CapHeight=730, StemV=80, FontFile2=c.pdf.make_stream(data))
    cid = D(Type=N.Font, Subtype=N.CIDFontType2, BaseFont=N("/ABCDEF+DejaVuSans"), CIDToGIDMap=N.Identity, DW=636,
            CIDSystemInfo=D(Registry=pikepdf.String("Adobe"), Ordering=pikepdf.String("Identity"), Supplement=0),
            FontDescriptor=c.pdf.make_indirect(desc), W=pikepdf.Array([x for ch in chars for x in (gid[ch], pikepdf.Array([wid[ch]]))]))
    c.res.Font.F1 = c.pdf.make_indirect(D(Type=N.Font, Subtype=N.Type0, BaseFont=N("/ABCDEF+DejaVuSans"), Encoding=enc,
                                          DescendantFonts=[c.pdf.make_indirect(cid)], ToUnicode=tou))
    _plain(c)
    _points(c, r)


def tint_calculator(c: Canvas, r: random.Random) -> None:
    N = pikepdf.Name
    fn = c.pdf.make_stream(b"{ dup %.2f mul exch dup %.2f mul exch %.2f mul 0 }" % (r.uniform(0.6, 1), r.uniform(0.2, 0.6), r.random()),
                           FunctionType=4, Domain=[0, 1], Range=[0, 1, 0, 1, 0, 1, 0, 1])
    c.res.ColorSpace.Spot = pikepdf.Array([N.Separation, N("/PANTONE#20300#20C"), N.DeviceCMYK, fn])
    names = ["Ant", "Bee", "Cat", "Dog"]
    c.axes(50, 50, 350, 260, [(90 + 73 * i, s) for i, s in enumerate(names)], scale(0, 50, [0, 10, 20, 30, 40, 50], 50, 260))
    for i in range(4):
        c.op(f"/Spot cs {0.25 * (i + 1):g} scn {70 + 73 * i} 50.4 40 {r.uniform(60, 190):.2f} re f")


def label_pieces(c: Canvas, r: random.Random) -> None:
    """One label in two pieces, the others whole."""
    at = r.choice([230, 290, 350])
    xt = scale(0, 2500, [0, 500, 1000, 1500, 2000, 2500], 50, 350)
    c.axes(50, 50, 350, 260, [(x, "" if x == at else s) for x, s in xt], scale(0, 50, [0, 10, 20, 30, 40, 50], 50, 260))
    gap = r.uniform(2.8, 3.95)
    c.res.Font.F2 = pikepdf.Dictionary(Type=pikepdf.Name.Font, Subtype=pikepdf.Name.Type1, BaseFont=pikepdf.Name("/Helvetica-Bold"))
    a, b = {230: ("1", "500"), 290: ("2", "000"), 350: ("2", "500")}[at]
    wa, wb = c.width(a, 8), c.width(b, 8)
    c.text(at - (wa + gap + wb) / 2, 36.9, a)
    c.text(at - (wa + gap + wb) / 2 + wa + gap, 36.9, b, font="F2")
    _points(c, r)


def pixel_strip(c: Canvas, r: random.Random) -> None:
    """A heat map, its colour bar an inline picture one pixel wide."""
    n = r.choice([64, 100, 256])

    def ramp(f: float) -> tuple[float, float, float]:
        return (f, 0.25 + 0.5 * f, 1 - f)
    data = b"".join(bytes(round(255 * v) for v in ramp(1 - k / (n - 1))) for k in range(n))
    xs, ys = ["Ant", "Bee", "Cat", "Dog"], ["one", "two", "three", "four"]
    c.axes(50, 50, 290, 260, [(80 + 60 * i, s) for i, s in enumerate(xs)], [(76.25 + 52.5 * i, s) for i, s in enumerate(ys)])
    for i in range(4):
        for j in range(4):
            c.box(50 + 60 * i, 50 + 52.5 * j, 110 + 60 * i, 102.5 + 52.5 * j, ramp(round(r.random() * (n - 1)) / (n - 1)))
    c.op(f"q 12 0 0 210 310 50 cm\nBI /W 1 /H {n} /BPC 8 /CS /RGB /F /Fl ID ")
    c.ops[-1] += zlib.compress(data) + b"\nEI Q"
    c.box(310, 50, 322, 260, None, BLACK)
    for y, s in scale(0, 100, [0, 25, 50, 75, 100], 50, 260):
        c.line([(322, y), (325.5, y)])
        c.text(328, y - 2.8, s)


def type3_plus(c: Canvas, r: random.Random) -> None:
    N, D = pikepdf.Name, pikepdf.Dictionary
    t = r.uniform(30, 45)
    plus = [(-t, 290), (t, 290), (t, t), (290, t), (290, -t), (t, -t), (t, -290), (-t, -290), (-t, -t), (-290, -t), (-290, t), (-t, t)]
    proc = "840 0 0 0 840 740 d1 " + " ".join(f"{420 + x:.0f} {360 + y:.0f} {'l' if i else 'm'}" for i, (x, y) in enumerate(plus)) + " h f"
    tou = c.pdf.make_stream(b"/CIDInit /ProcSet findresource begin 12 dict begin begincmap /CMapType 2 def\n"
                            b"1 begincodespacerange <00> <FF> endcodespacerange\n1 beginbfchar\n<2B> <E001>\nendbfchar endcmap end end")
    c.res.Font.F3 = D(Type=N.Font, Subtype=N.Type3, FontBBox=[0, 0, 840, 740], FontMatrix=[0.001, 0, 0, 0.001, 0, 0],
                      FirstChar=43, LastChar=43, Widths=[840], ToUnicode=tou, Resources=D(),
                      Encoding=D(Type=N.Encoding, Differences=pikepdf.Array([43, N("/g601")])),
                      CharProcs=D(g601=c.pdf.make_stream(proc.encode())))
    _plain(c)
    _points(c, r)
    c.text(50, 264, "+", font="F3")
    c.text(56.8, 264, "1e6")


def twin_glyphs(c: Canvas, r: random.Random) -> None:
    """Digits under made-up names ("s4"), each drawn as the digit of that
    name's own glyph in the same font."""
    from fontTools.fontBuilder import FontBuilder
    from fontTools.pens.recordingPen import DecomposingRecordingPen
    from fontTools.pens.ttGlyphPen import TTGlyphPen
    from fontTools.ttLib import TTFont
    N, D = pikepdf.Name, pikepdf.Dictionary
    tt = TTFont(font_path())
    gs, em = tt.getGlyphSet(), tt["head"].unitsPerEm
    words = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]
    order = [".notdef"] + words + [f"s{k}" for k in range(10)]
    glyphs, widths = {".notdef": TTGlyphPen(None).glyph()}, {".notdef": (600, 0)}
    for k, w in enumerate(words):
        for name in (w, f"s{k}"):
            rec, pen = DecomposingRecordingPen(gs), TTGlyphPen(None)
            gs[w].draw(rec)
            rec.replay(pen)
            glyphs[name] = pen.glyph()
            widths[name] = (gs[w].width, 0)
    fb = FontBuilder(em, isTTF=True)
    fb.setupGlyphOrder(order)
    fb.setupCharacterMap({0xE000 + k: f"s{k}" for k in range(10)})
    fb.setupGlyf(glyphs)
    fb.setupHorizontalMetrics(widths)
    fb.setupHorizontalHeader(ascent=round(0.93 * em), descent=-round(0.24 * em))
    fb.setupOS2()
    fb.setupPost()
    buf = io.BytesIO()
    fb.font.save(buf)
    desc = D(Type=N.FontDescriptor, FontName=N("/ABCDEF+Copied"), Flags=4, FontBBox=[0, -240, 1000, 930], ItalicAngle=0,
             Ascent=930, Descent=-240, CapHeight=730, StemV=80, FontFile2=c.pdf.make_stream(buf.getvalue()))
    c.res.Font.F1 = D(Type=N.Font, Subtype=N.TrueType, BaseFont=N("/ABCDEF+Copied"), FirstChar=1, LastChar=10, Widths=[636] * 10,
                      FontDescriptor=c.pdf.make_indirect(desc),
                      Encoding=D(Type=N.Encoding, Differences=pikepdf.Array([1] + [N(f"/s{k}") for k in range(10)])))
    c.code = lambda s: "".join(chr(int(ch) + 1) for ch in s)
    _plain(c)
    _points(c, r)


def prefix_steps(c: Canvas, r: random.Random) -> None:
    vals = [10, 20, 50, 100, 200, 500, 1000, 2000, 5000]
    xt = [(50 + 300 * math.log10(v / 10) / math.log10(500), str(v if v < 1000 else v // 1000)) for v in vals]
    c.axes(50, 50, 350, 260, xt, scale(0, 50, [0, 10, 20, 30, 40, 50], 50, 260))
    _points(c, r)


def past_caption(c: Canvas, r: random.Random) -> None:
    """A bar chart, its caption, and close under that the next figure."""
    names = ["Ant", "Bee", "Cat", "Dog"]
    c.h = 420
    c.axes(50, 210, 350, 390, [(90 + 73 * i, s) for i, s in enumerate(names)], scale(0, 50, [0, 10, 20, 30, 40, 50], 210, 390))
    for i in range(4):
        c.box(70 + 73 * i, 210.4, 110 + 73 * i, r.uniform(260, 380))
    c.text(50, 182, "Figure 1: Number of animals of each kind seen in the first week of the study", 9)
    for i in range(6):
        c.circle(80 + 45 * i, 150 + r.uniform(-6, 12), r.choice([4, 5, 6]), r.choice([BLUE, BLACK]))
    c.text(50, 110, "Figure 2: The six stations", 9)


def ray_markers(c: Canvas, r: random.Random) -> None:
    _plain(c)
    n, d = r.choice([3, 4, 5, 6]), r.uniform(2.5, 4)
    turn = r.choice([0, math.pi / 4])
    for i in range(12):
        x, y = 62 + 23 * i, r.uniform(75, 235)
        pts = [(x, y)]
        for k in range(n):
            a = turn + 2 * math.pi * k / n
            pts += [(x + d * math.cos(a), y + d * math.sin(a)), (x, y)]
        c.line(pts, BLUE)


def turned_figures(c: Canvas, r: random.Random) -> None:
    """An upright page of text with two figures set sideways, each a form."""
    N = pikepdf.Name
    c.w, c.h = 612, 792
    for k in range(6):
        c.text(72, 750 - 10 * k, "The animals were counted at each of the stations in the morning and again at night.", 10)
    for k, at in enumerate(((400, 370), (400, 60))):
        f = Canvas()
        f.axes(50, 50, 300, 220, [], [(y, "") for y, _s in scale(0, 50, [0, 10, 20, 30, 40, 50], 50, 220)])
        for y, s in scale(0, 50, [0, 10, 20, 30, 40, 50], 50, 220):
            f.text(42, y, s, at="c", turn=90)         # (R's labels, read up the axis)
        for i, s in enumerate(["Ant", "Bee", "Cat", "Dog", "Eel"]):
            f.box(60 + 48 * i, 50.4, 98 + 48 * i, r.uniform(80, 210))
            f.text(79 + 48 * i, 36, s, at="c")
        f.text(20, 135, "Count", at="c", turn=90)
        form = c.pdf.make_stream(b"\n".join(f.ops), Type=N.XObject, Subtype=N.Form, BBox=[0, 0, 320, 240],
                                 Resources=pikepdf.Dictionary(Font=pikepdf.Dictionary(F1=pikepdf.Dictionary(
                                     Type=N.Font, Subtype=N.Type1, BaseFont=N.Helvetica, Encoding=N.WinAnsiEncoding))))
        c.res.XObject[f"/Fm{k}"] = form
        c.op(f"q 0 1 -1 0 {at[0]} {at[1]} cm /Fm{k} Do Q")
    c.text(72, 40, "Figures 1 and 2: Counts by the hour at the two stations.", 10)


def outlined_multiplier(c: Canvas, r: random.Random) -> None:
    _plain(c, outlined=True)
    _points(c, r)
    c.outlined(50, 264, r.choice(["1e\u22126", "1e\u22124", "1e6"]))


def facet_two_names(c: Canvas, r: random.Random) -> None:
    """A row of panels under strips, one or two of them with two categories."""
    x, ticks, points = 50.0, r.random() < 0.5, r.random() < 0.5
    sets = [["Ant", "Bee", "Cat"], ["Bug", "Story"], ["Dog", "Eel", "Fox"], ["Task", "Epic"]]
    first = sets[0]
    rest = sets[1:]
    r.shuffle(rest)
    for k, names in enumerate([first] + rest[:r.randint(2, 3)]):
        w = 27.0 * len(names)
        c.box(x, 240, x + w, 254, (0.85, 0.85, 0.85), BLACK if r.random() < 0.5 else None)
        c.text(x + w / 2, 244, ["XD", "UG", "TI", "ME"][k], at="c")
        c.box(x, 50, x + w, 240, None, BLACK)
        for i, s in enumerate(names):
            cx = x + 13.5 + 27 * i
            if ticks:
                c.line([(cx, 50), (cx, 47)])
            c.text(cx, 37, s, at="c")
            if points:
                for _ in range(4):
                    c.circle(cx, r.uniform(60, 230), 4)
            else:
                c.box(cx - 9, 50.4, cx + 9, r.uniform(90, 220))
        if k == 0:
            for y, s in scale(0, 50, [0, 10, 20, 30, 40, 50], 50, 240):
                c.line([(x, y), (x - 3, y)])
                c.text(x - 5, y - 2.8, s, at="r")
        x += w + r.choice([4.0, 5.5])


def alternating_lattice(c: Canvas, r: random.Random) -> None:
    """R's lattice: frames under strips, the scales alternating round the
    outside, column by column and row by row."""
    cols, rows, gap = r.choice([2, 3]), r.choice([2, 3]), r.choice([0.0, 6.0, 8.0])
    w, h = 110.0, 90.0
    c.w, c.h = 110 + cols * (w + gap), 110 + rows * (h + 14 + gap)
    top = 50 + rows * (h + 14 + gap) - gap
    right = 50 + cols * (w + gap) - gap
    for i in range(cols):
        for j in range(rows):
            x0, y0 = 50 + (w + gap) * i, 50 + (h + 14 + gap) * j
            c.box(x0, y0, x0 + w, y0 + h, None, BLACK)
            c.box(x0, y0 + h, x0 + w, y0 + h + 14, (1.0, 0.9, 0.8), BLACK)
            c.text(x0 + w / 2, y0 + h + 4, "ABCDEFGHI"[cols * j + i] + "rea", at="c")
            _points(c, r, x0, y0, x0 + w, y0 + h, 7)
            if i == 0 and j % 2 == 0 or i == cols - 1 and j % 2:
                for y, s in scale(0, 50, [10, 20, 30, 40], y0, y0 + h):
                    x, d = (right, 3) if j % 2 else (50, -3)
                    c.line([(x, y), (x + d, y)])
                    c.text(x + 5 * d / 3, y - 2.8, s, at="l" if j % 2 else "r")
        for x, s in scale(0, 10, [2, 4, 6, 8], 50 + (w + gap) * i, 50 + (w + gap) * i + w):
            y, d = (top, 3) if i % 2 else (50, -3)
            c.line([(x, y), (x, y + d)])
            c.text(x, y + (6 if i % 2 else -13), s, at="c")


def far_numbers(c: Canvas, r: random.Random) -> None:
    """A label missing at one tick, a number of the page far under it."""
    c.axes(50, 80, 350, 280, [(50, "0"), (110, "2"), (170, "4"), (230, "6"), (290, ""), (350, "10")],
           scale(0, 50, [0, 10, 20, 30, 40, 50], 80, 280))
    c.text(290, r.uniform(28, 42), "8", at="c")
    _points(c, r, y0=80, y1=280)


def sliver_legend(c: Canvas, r: random.Random) -> None:
    """Plus markers beside a legend's numbers, a few points apart."""
    _plain(c)
    for i in range(12):
        x, y = 62 + 23 * i, r.uniform(75, 160)
        c.line([(x - 3, y), (x + 3, y)], BLUE)
        c.line([(x, y - 3), (x, y + 3)], BLUE)
    for k, s in enumerate(("7", "5")):
        for j, q in enumerate(("2", "4")):
            x, y = 200 + 60 * j, 230 + 8.4 * k
            c.line([(x - 3, y), (x + 3, y)], BLUE)
            c.line([(x, y - 3), (x, y + 3)], BLUE)
            c.text(x + 6, y - 2, q if k == 0 else s, 6)


def polar(c: Canvas, r: random.Random) -> None:
    cx, cy, rad = 200, 150, 110
    c.line([(cx - rad, cy), (cx + rad, cy)])
    c.line([(cx, cy - rad), (cx, cy + rad)])
    for k in range(1, 5):
        c.circle(cx, cy, 2 * rad * k / 4, None, GREY)
        c.line([(cx + rad * k / 4, cy), (cx + rad * k / 4, cy - 3)])
        c.text(cx + rad * k / 4, cy - 12, str(5 * k), at="c")
        c.line([(cx, cy + rad * k / 4), (cx - 3, cy + rad * k / 4)])
        c.text(cx - 5, cy + rad * k / 4 - 2.8, str(5 * k), at="r")
    for a in range(0, 360, 45):
        c.line([(cx, cy), (cx + rad * math.cos(math.radians(a)), cy + rad * math.sin(math.radians(a)))], GREY, 0.4)
        c.text(cx + (rad + 12) * math.cos(math.radians(a)), cy + (rad + 12) * math.sin(math.radians(a)) - 2.8, f"{a}\xb0", at="c")
    for _ in range(12):
        a, d = r.uniform(0, 2 * math.pi), r.uniform(0.2, 0.95) * rad
        c.circle(cx + d * math.cos(a), cy + d * math.sin(a), 5)


def outlined_rings(c: Canvas, r: random.Random) -> None:
    """Closed contour lines, each filled between its two sides."""
    _plain(c)
    for k in range(r.randint(2, 4)):
        a, b, w, n = 125 - 28 * k, 90 - 20 * k, r.uniform(0.4, 0.8), r.choice([60, 90, 120])
        sides = []
        for d in (w, -w):
            turn = [2 * math.pi * i / n * (1 if d > 0 else -1) for i in range(n)]
            sides.append(" ".join(f"{200 + (a + d) * math.cos(t):.3f} {155 + (b + d) * math.sin(t) + 5 * math.sin(2 * t):.3f} {'l' if i else 'm'}"
                                  for i, t in enumerate(turn)) + " h")
        c.op("{:.3f} {:.3f} {:.3f} rg ".format(*COLOURS[k]) + " ".join(sides) + " f")


def cid_plus(c: Canvas, r: random.Random) -> None:
    """The offset "+1e6", its plus from a composite font whose map gives a
    private-use code and whose program names no glyph (XeTeX's subsets)."""
    from fontTools.fontBuilder import FontBuilder
    from fontTools.pens.t2CharStringPen import T2CharStringPen
    N, D = pikepdf.Name, pikepdf.Dictionary
    t = r.uniform(30, 45)
    plus = [(-t, 290), (t, 290), (t, t), (290, t), (290, -t), (t, -t), (t, -290), (-t, -290), (-t, -t), (-290, -t), (-290, t), (-t, t)]
    pen = T2CharStringPen(840, None)
    for i, (x, y) in enumerate(plus):
        (pen.lineTo if i else pen.moveTo)((round(420 + x), round(360 + y)))
    pen.closePath()
    fb = FontBuilder(1000, isTTF=False)
    fb.setupGlyphOrder([".notdef", "cid00001"])
    fb.setupCharacterMap({})
    fb.setupCFF("ABCDEF+Shapes", {}, {".notdef": T2CharStringPen(840, None).getCharString(), "cid00001": pen.getCharString()}, {})
    program = c.pdf.make_stream(fb.font["CFF "].compile(fb.font), Subtype=N.CIDFontType0C)
    info = D(Registry=pikepdf.String("Adobe"), Ordering=pikepdf.String("Identity"), Supplement=0)
    desc = D(Type=N.FontDescriptor, FontName=N("/ABCDEF+Shapes"), Flags=4, FontBBox=[0, 0, 840, 740], ItalicAngle=0,
             Ascent=740, Descent=0, CapHeight=700, StemV=80, FontFile3=program)
    cid = D(Type=N.Font, Subtype=N.CIDFontType0, BaseFont=N("/ABCDEF+Shapes"), CIDSystemInfo=info, DW=840,
            FontDescriptor=c.pdf.make_indirect(desc))
    tou = c.pdf.make_stream(b"/CIDInit /ProcSet findresource begin 12 dict begin begincmap /CMapType 2 def\n"
                            b"1 begincodespacerange <0000> <FFFF> endcodespacerange\n1 beginbfchar\n<0001> <EE47>\nendbfchar endcmap end end")
    c.res.Font.F3 = D(Type=N.Font, Subtype=N.Type0, BaseFont=N("/ABCDEF+Shapes"), Encoding=N("/Identity-H"),
                      DescendantFonts=[c.pdf.make_indirect(cid)], ToUnicode=tou)
    _plain(c)
    _points(c, r)
    c.op("0 0 0 rg BT /F3 8 Tf 50 264 Td <0001> Tj ET")
    c.text(56.8, 264, "1e6")


def thin_plot(c: Canvas, r: random.Random, points: int = 12) -> None:
    """A plot a few points high, two labels to each scale."""
    h = r.uniform(8.5, 11.5)
    c.axes(50, 150, 350, 150 + h, scale(0, 10, [2, 8], 50, 350), scale(0, 5, [0, 5], 150, 150 + h), size=3)
    for i in range(points):
        c.circle(62 + 288 / points * i, 150 + r.uniform(0.2, 0.8) * h, 2)


def size_key(c: Canvas, r: random.Random) -> None:
    """The same with two dots in it: a key, no plot."""
    thin_plot(c, r, 2)


def tiled_bars(c: Canvas, r: random.Random) -> None:
    """A histogram, neighbours of one height in one fill, each bar's
    outline drawn by itself (Octave through Qt)."""
    _plain(c)
    n = r.choice([10, 11, 12])
    w = 280 / n
    tops = [r.uniform(80, 240) for _ in range(n)]
    k = r.randrange(1, n - 2)
    m = r.choice([2, 3]) if k + 3 <= n else 2
    tops[k:k + m] = [tops[k]] * m
    c.op("{:.3f} {:.3f} {:.3f} rg".format(*BLUE))
    i = 0
    while i < n:
        j = i + (m if i == k else 1)
        foot = [60 + w * q for q in range(i, j + 1)]
        c.op(" ".join(f"{x:.3f} 50 {'l' if q else 'm'}" for q, x in enumerate(foot)) +
             f" {foot[-1]:.3f} {tops[i]:.3f} l {foot[0]:.3f} {tops[i]:.3f} l {foot[0]:.3f} 50 l h f")
        i = j
    for i in range(n):
        c.box(60 + w * i, 50, 60 + w * (i + 1), tops[i], None, BLACK)


def bare_boxes(c: Canvas, r: random.Random) -> None:
    """Box plots without their boxes: median, whiskers and caps
    (matplotlib's boxplot(showbox=False))."""
    names = ["Ant", "Bee", "Cat", "Dog", "Eel"][:r.randint(3, 5)]
    step = 300 / len(names)
    at = [50 + step * (i + 0.5) for i in range(len(names))]
    c.axes(50, 50, 350, 260, list(zip(at, names)), scale(0, 50, [0, 10, 20, 30, 40, 50], 50, 260))
    half = r.uniform(10, 18)
    for x in at:
        low, q1, med, q3, high = (r.uniform(a, a + 25) for a in (60, 95, 130, 165, 200))
        c.line([(x, q1), (x, low)])
        c.line([(x, q3), (x, high)])
        for y in (low, high):
            c.line([(x - half / 2, y), (x + half / 2, y)])
        c.line([(x - half, med), (x + half, med)], COLOURS[1])


def flat_violins(c: Canvas, r: random.Random) -> None:
    """Violins of samples of one value each: level strokes half the
    categories' spacing wide, or outlines there and back."""
    names = ["Ant", "Bee", "Cat", "Dog", "Eel", "Fox"][:r.randint(4, 6)]
    step, whole = 300 / len(names), r.random() < 0.5
    at = [50 + step * (i + 0.5) for i in range(len(names))]
    c.axes(50, 50, 350, 260, list(zip(at, names)), scale(0, 50, [5, 15, 25, 35, 45], 50, 260))
    for x in at:
        y, w = r.uniform(75, 235), step / 2
        if whole:
            there = [(x - w / 2 + w * k / 20, y) for k in range(21)]
            c.poly([*there, *there[-2:0:-1]], BLUE)
        else:
            c.line([(x - w / 2, y), (x + w / 2, y)], BLUE, 1)


def hidden_copies(c: Canvas, r: random.Random) -> None:
    """wkhtmltopdf's markers: the whole shape fully transparent, then the
    face, then its edge as a filled ring."""
    c.pdf.docinfo["/Creator"], c.pdf.docinfo["/Producer"] = "wkhtmltopdf 0.12.6", "Qt 5.15.13"
    c.res.ExtGState = pikepdf.Dictionary(G0=pikepdf.Dictionary(ca=0, CA=0), G1=pikepdf.Dictionary(ca=1, CA=1))
    _plain(c)
    edge = r.random() < 0.5
    for i in range(12):
        x, y, d, rgb = 62 + 23 * i, r.uniform(75, 235), r.choice([5, 6, 7]), COLOURS[i % 2]
        c.op("/G0 gs")
        c.circle(x, y, d, BLACK)
        c.op("/G1 gs")
        c.circle(x, y, d, rgb)
        if edge:
            c.op("{:.3f} {:.3f} {:.3f} rg".format(*rgb))
            for k, a in enumerate((d / 2 + 0.4, d / 2 - 0.4)):
                q = 0.5523 * a
                s = 1 if k == 0 else -1
                c.op(f"{x + a:.3f} {y:.3f} m {x + a:.3f} {y + s * q:.3f} {x + q:.3f} {y + s * a:.3f} {x:.3f} {y + s * a:.3f} c "
                     f"{x - q:.3f} {y + s * a:.3f} {x - a:.3f} {y + s * q:.3f} {x - a:.3f} {y:.3f} c "
                     f"{x - a:.3f} {y - s * q:.3f} {x - q:.3f} {y - s * a:.3f} {x:.3f} {y - s * a:.3f} c "
                     f"{x + q:.3f} {y - s * a:.3f} {x + a:.3f} {y - s * q:.3f} {x + a:.3f} {y:.3f} c h")
            c.op("f")


def two_left_scales(c: Canvas, r: random.Random) -> None:
    """A plot with two scales at its left, the second on a line of its own:
    two readings of one plot."""
    x, top = 50 - r.uniform(16, 26), r.choice([5, 200, 1000])
    c.axes(50, 50, 350, 260, scale(0, 10, [0, 2, 4, 6, 8, 10], 50, 350), scale(0, 50, [0, 10, 20, 30, 40, 50], 50, 260), size=6)
    c.line([(x, 50), (x, 260)])
    for y, s in scale(0, top, [0, top / 5, 2 * top / 5, 3 * top / 5, 4 * top / 5, top], 50, 260):
        c.line([(x, y), (x - 3.5, y)])
        c.text(x - 5.5, y - 2.1, s, 6, "r")
    _points(c, r)


# name: (the rules it is aimed at, by function; what draws it)
DRAWINGS: dict[str, tuple[tuple[str, ...], Draw]] = {
    "candles": (("_price_days", "find_price_days", "_bodies"), lambda c, r: _days(c, r, True)),
    "ohlc": (("_price_days", "find_price_days"), lambda c, r: _days(c, r, False)),
    "size-legend": (("_size_legend_keys",), size_legend),
    "rounded-bars": (("_polygon_rounded_box",), rounded_bars),
    "embedded-cmap": (("_embedded_cmap",), embedded_cmap),
    "tint-calculator": (("_calculator", "tint_function"), tint_calculator),
    "label-pieces": (("_joins",), label_pieces),
    "pixel-strip": (("strip_pixels",), pixel_strip),
    "type3-plus": (("type3_shape_char", "_shape_of"), type3_plus),
    "twin-glyphs": (("outline_twin",), twin_glyphs),
    "prefix-steps": (("_prefix_steps",), prefix_steps),
    "past-caption": (("_past_caption",), past_caption),
    "ray-markers": (("_rays_from_hub",), ray_markers),
    "turned-figures": (("turned_parts",), turned_figures),
    "outlined-multiplier": (("join_e_notation",), outlined_multiplier),
    "facet-two-names": (("_cell_category_axis",), facet_two_names),
    "alternating-lattice": (("strip_cell_graphs",), alternating_lattice),
    "far-numbers": (("_off_row_dropped",), far_numbers),
    "sliver-legend": (("_two_label_sliver",), sliver_legend),
    "outlined-rings": (("_outlined_ring",), outlined_rings),
    "polar": (("drop_covered_graphs",), polar),
    "cid-plus": (("shape_char", "_shape_of"), cid_plus),
    "size-key": (("_two_label_sliver",), size_key),
    "tiled-bars": (("_run_together",), tiled_bars),
    "bare-boxes": (("boxless_boxes",), bare_boxes),
    "flat-violins": (("_flat_violins",), flat_violins),
    "two-left-scales": (("note_decisions",), two_left_scales),
    "hidden-copies": (("merge_invisible_copies",), hidden_copies),
}


def draw(name: str, seed: int, path: str) -> None:
    """Drawing `name`, varied by `seed`, written to `path`."""
    c = Canvas()
    DRAWINGS[name][1](c, random.Random(f"{name}:{seed}"))
    c.save(path)
