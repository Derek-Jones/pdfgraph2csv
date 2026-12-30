"""habits.py: the drawing habits of producers pdf-stress cannot run
(InDesign, Illustrator, Excel for Mac, Distiller, PDF-XChange, JMP,
Chrome), put into a drawn PDF by rewriting its content streams with
pikepdf (SPEC.md section 3.11).  Each habit leaves the picture as it was
(to within a few hundredths of a point), so the case's truth stands.

- split-paths: every stroked path one subpath, and every straight
  segment one stroke;
- split-dashes: a dashed straight line drawn as one solid stroke a dash;
- fill-stroke: a path filled and stroked (B, b) drawn as a fill and a
  stroke, the stroke 0.02 pt to the right;
- outline-strokes: a straight stroke drawn as the filled outline of each
  of its segments;
- round-coords: path coordinates rounded to 0.2 pt on the page
  (PDF-XChange);
- repeat-text: every text object drawn twice;
- glyph-tj: text shown one glyph a show operator;
- no-tounicode: the fonts' ToUnicode maps removed;
- marker-forms: each small filled or stroked path (a marker) drawn from
  a form XObject, the same marker from the same form;
- polygonise: every stroke, curves flattened and dashes cut, drawn as a
  filled quadrilateral a piece, each closed by a fifth segment back to
  its start (Acrobat Distiller 2.0 for Mac: Dev_productivity_commercial_
  software-005's lines, axes and ticks);
- split-at-vertex: a stroked line of three points or more drawn as two
  paths meeting at its middle vertex, each traced out and back
  (roache_fundamentals_2009-266's curves);
- split-runs: a text run cut where a number meets other characters, each
  piece shown on its own 0.1 em after the last (roache's exponent signs
  set apart from their digits); it moves text, by 0.1 em a cut;
- split-words: a text run shown a word at a time, the space between two
  left out and stepped over (names set word by word: Word's PDFs); it
  moves text by the little its space differs from 0.3 em.

(The last three from the user's PDFs of 2026-12-20: pdf-stress
suggestions of that day, section 3 item 3.)

The page's content is rewritten, and the content of the forms it draws
(round-coords: the page's own content only, a form's place on the page
being known only where it is drawn).
"""
from __future__ import annotations

import math
from typing import Any

HABITS = ["split-paths", "split-dashes", "fill-stroke", "outline-strokes", "round-coords",
          "repeat-text", "glyph-tj", "no-tounicode", "marker-forms", "polygonise", "split-at-vertex", "split-runs", "split-words"]

ROUND_PT = 0.2          # round-coords: PDF-XChange's grid on the page
APART_PT = 0.02         # fill-stroke: the stroke this far from the fill
MARKER_PT = 12.0        # marker-forms: a path this size or smaller (user space) is a marker
MARKER_FONT_WORDS = ("Dingbat", "PiStd", "Wingding", "Webding")   # repeat-text: fonts of markers
MARKER_FORM = "/PdfStressMk"   # marker-forms: the forms' names
DASH_MAX = 2000         # split-dashes: at most this many dashes a line (else the line is kept)
CURVE_PIECES = 8        # polygonise: a curve flattened into this many straight pieces
RUN_GAP = 100           # split-runs: the gap between pieces, thousandths of an em (TJ units)

WORD_GAP = 300          # split-words: a space, thousandths of an em (Helvetica's 278, DejaVu Sans's 318)

PAINT = {"S", "s", "f", "F", "f*", "B", "B*", "b", "b*", "n"}
CONSTRUCT = {"m", "l", "c", "v", "y", "h", "re"}
STROKE_COLOUR = {"G": "g", "RG": "rg", "K": "k", "CS": "cs", "SC": "sc", "SCN": "scn"}

Matrix = tuple[float, float, float, float, float, float]
Op = tuple[list[Any], str]
IDENTITY: Matrix = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)


def _mul(a: Matrix, b: Matrix) -> Matrix:
    """a then b (PDF order: a point times a, then times b)."""
    return (a[0] * b[0] + a[1] * b[2], a[0] * b[1] + a[1] * b[3],
            a[2] * b[0] + a[3] * b[2], a[2] * b[1] + a[3] * b[3],
            a[4] * b[0] + a[5] * b[2] + b[4], a[4] * b[1] + a[5] * b[3] + b[5])


def _apply(m: Matrix, x: float, y: float) -> tuple[float, float]:
    return m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5]


def _inverse(m: Matrix) -> Matrix | None:
    det = m[0] * m[3] - m[1] * m[2]
    if abs(det) < 1e-12:
        return None
    a, b, c, d = m[3] / det, -m[1] / det, -m[2] / det, m[0] / det
    return (a, b, c, d, -(m[4] * a + m[5] * c), -(m[4] * b + m[5] * d))


def _num(v: Any) -> float:
    return float(v)


def _ops(stream: Any) -> list[Op]:
    """A content stream's operators as ([operands], name); an inline image
    kept whole as ([image], "INLINE")."""
    import pikepdf
    out: list[Op] = []
    for ins in pikepdf.parse_content_stream(stream):
        if isinstance(ins, pikepdf.ContentStreamInlineImage):
            out.append(([ins], "INLINE"))
        else:
            out.append((list(ins.operands), str(ins.operator)))
    return out


def _unparse(ops: list[Op]) -> bytes:
    import pikepdf
    items: list[Any] = []
    for operands, op in ops:
        if op == "INLINE":
            items.append(operands[0])
        else:
            items.append(pikepdf.ContentStreamInstruction(operands, pikepdf.Operator(op)))
    return bytes(pikepdf.unparse_content_stream(items))


def _subpaths(path: list[Op]) -> list[list[Op]]:
    """A path's construction operators, one list a subpath (re its own)."""
    out: list[list[Op]] = []
    for operands, op in path:
        if op in ("m", "re") or not out:
            out.append([])
        out[-1].append((operands, op))
    return out


def _straight(sub: list[Op]) -> list[tuple[float, float]] | None:
    """The points of a subpath of m and l only (h closing it back to the
    start), else None."""
    pts: list[tuple[float, float]] = []
    for operands, op in sub:
        if op in ("m", "l"):
            pts.append((_num(operands[0]), _num(operands[1])))
        elif op == "h" and pts:
            pts.append(pts[0])
        else:
            return None
    return pts if len(pts) >= 2 else None


def _seg(a: tuple[float, float], b: tuple[float, float]) -> list[Op]:
    return [([a[0], a[1]], "m"), ([b[0], b[1]], "l")]


def _bbox(path: list[Op]) -> tuple[float, float, float, float] | None:
    xs: list[float] = []
    ys: list[float] = []
    for operands, op in path:
        nums = [_num(v) for v in operands]
        if op == "re":
            x, y, w, h = nums
            xs += [x, x + w]
            ys += [y, y + h]
        else:
            xs += nums[0::2]
            ys += nums[1::2]
    if not xs:
        return None
    return min(xs), min(ys), max(xs), max(ys)


class _State:
    """What the rewriting follows of the graphics state (saved by q)."""

    def __init__(self) -> None:
        self.ctm: Matrix = IDENTITY
        self.lw = 1.0
        self.cap = 0
        self.dash: tuple[list[float], float] = ([], 0.0)
        self.stroke_colour: list[Op] = []     # the operators that set it, as fill operators

    def copy(self) -> _State:
        s = _State()
        s.ctm, s.lw, s.cap, s.dash, s.stroke_colour = self.ctm, self.lw, self.cap, self.dash, list(self.stroke_colour)
        return s


class Rewriter:
    """One habit applied to content streams."""

    def __init__(self, pdf: Any, habit: str) -> None:
        self.pdf = pdf
        self.habit = habit
        self.forms: dict[bytes, str] = {}         # marker-forms: content -> name
        self.new_xobjects: dict[str, Any] = {}
        self.fonts: dict[str, int] = {}           # the stream's fonts: bytes a character code
        self.marker_fonts: set[str] = set()       # its fonts whose glyphs are markers

    # -- the operators of one stream -------------------------------------
    def stream(self, ops: list[Op], page_space: bool) -> list[Op]:
        out: list[Op] = []
        st = _State()
        stack: list[_State] = []
        path: list[Op] = []
        text: list[Op] | None = None
        font_bytes = 1
        for operands, op in ops:
            if text is not None:
                text.append((operands, op))
                if op == "Tf":
                    font_bytes = self.fonts.get(str(operands[0]), 1)
                if op == "ET":
                    out += self.text(text, font_bytes)
                    text = None
                continue
            if op == "BT":
                text = [(operands, op)]
                continue
            if op in CONSTRUCT:
                path.append((operands, op))
                continue
            if op in ("W", "W*"):
                out += path
                path = []
                out.append((operands, op))
                continue
            if op in PAINT:
                out += self.paint(path, op, st, page_space)
                path = []
                continue
            if op == "q":
                stack.append(st.copy())
            elif op == "Q" and stack:
                st = stack.pop()
            elif op == "cm" and len(operands) == 6:
                st.ctm = _mul(tuple(_num(v) for v in operands), st.ctm)  # type: ignore[arg-type]
            elif op == "w" and operands:
                st.lw = _num(operands[0])
            elif op == "J" and operands:
                st.cap = int(_num(operands[0]))
            elif op == "d" and len(operands) == 2:
                st.dash = ([_num(v) for v in operands[0]], _num(operands[1]))
            elif op in STROKE_COLOUR:
                if op == "CS":
                    st.stroke_colour = [(operands, "cs")]
                elif op in ("SC", "SCN"):
                    st.stroke_colour = [o for o in st.stroke_colour if o[1] == "cs"] + [(operands, STROKE_COLOUR[op])]
                else:
                    st.stroke_colour = [(operands, STROKE_COLOUR[op])]
            out.append((operands, op))
        out += path
        if text:
            out += text
        return out

    # -- paths --------------------------------------------------------------
    def paint(self, path: list[Op], op: str, st: _State, page_space: bool) -> list[Op]:
        h = self.habit
        stroke = op in ("S", "s")
        if op == "s":
            path, op = path + [([], "h")], "S"
        if h == "split-paths" and stroke:
            out: list[Op] = []
            for sub in _subpaths(path):
                pts = _straight(sub)
                if pts is None:
                    out += sub + [([], "S")]
                else:
                    for a, b in zip(pts, pts[1:]):
                        out += _seg(a, b) + [([], "S")]
            return out
        if h == "split-dashes" and stroke and st.dash[0] and any(st.dash[0]):
            return self.dashes(path, st) or path + [([], op)]
        if h == "fill-stroke" and op in ("B", "B*", "b", "b*"):
            closed = op.startswith("b")
            fill = "f*" if op.endswith("*") else "f"
            p2 = path + ([([], "h")] if closed else [])
            return (p2 + [([], fill)] + [([], "q"), ([1, 0, 0, 1, APART_PT, 0], "cm")] + p2
                    + [([], "S"), ([], "Q")])
        if h == "outline-strokes" and stroke and not (st.dash[0] and any(st.dash[0])):
            return self.outline(path, st) or path + [([], op)]
        if h == "round-coords" and page_space:
            return self.rounded(path, st) + [([], op)]
        if h == "marker-forms" and op != "n":
            return self.marker(path, op, st)
        if h == "polygonise" and stroke:
            return self.polygons(path, st) or path + [([], op)]
        if h == "split-at-vertex" and stroke and not (st.dash[0] and any(st.dash[0])):
            return self.out_and_back(path) or path + [([], op)]
        return path + [([], op)]

    def polygons(self, path: list[Op], st: _State) -> list[Op] | None:
        """A stroke as filled quadrilaterals, one a straight piece (curves
        flattened, dashes cut), each written as four corners and a fifth
        segment back to the first; joins filled by lengthening the pieces
        of an undashed line by lw/2 where they meet.  None when the stroke
        colour or width is not known."""
        if not st.stroke_colour and not _default_black(st):
            return None
        half = max(st.lw, 0.0) / 2
        if half == 0:
            return None
        dashed = bool(st.dash[0] and any(st.dash[0]))
        out: list[Op] = [([], "q")] + (st.stroke_colour or [([0], "g")])
        for line in _polylines(path):
            closed = len(line) > 2 and line[0] == line[-1]
            runs = _dash_runs(line, st.dash) if dashed else [line]
            if runs is None:
                return None
            for run in runs:
                last = len(run) - 2
                for k, (a, b) in enumerate(zip(run, run[1:])):
                    dx, dy = b[0] - a[0], b[1] - a[1]
                    n = math.hypot(dx, dy)
                    if n == 0:
                        continue
                    ux, uy = dx / n, dy / n
                    cap = half if st.cap in (1, 2) else 0.0
                    ea = half if (k > 0 or closed) and not dashed else cap
                    eb = half if (k < last or closed) and not dashed else cap
                    a2 = (a[0] - ux * ea, a[1] - uy * ea)
                    b2 = (b[0] + ux * eb, b[1] + uy * eb)
                    px, py = -uy * half, ux * half
                    c = [(a2[0] + px, a2[1] + py), (b2[0] + px, b2[1] + py),
                         (b2[0] - px, b2[1] - py), (a2[0] - px, a2[1] - py)]
                    out.append(([c[0][0], c[0][1]], "m"))
                    out += [([x, y], "l") for x, y in c[1:] + c[:1]]
                    out += [([], "h"), ([], "f")]
        return out + [([], "Q")]

    def out_and_back(self, path: list[Op]) -> list[Op] | None:
        """Each straight open subpath of three points or more as two
        strokes meeting at its middle vertex, each going out to its end
        and back; None when no subpath is such."""
        out: list[Op] = []
        done = False
        for sub in _subpaths(path):
            pts = _straight(sub)
            if pts is None or len(pts) < 3 or pts[0] == pts[-1]:
                out += sub + [([], "S")]
                continue
            k = len(pts) // 2
            for part in (pts[:k + 1], pts[k:]):
                there = part + part[-2::-1]
                out.append(([there[0][0], there[0][1]], "m"))
                out += [([x, y], "l") for x, y in there[1:]]
                out.append(([], "S"))
            done = True
        return out if done else None

    def dashes(self, path: list[Op], st: _State) -> list[Op] | None:
        """The straight subpaths of a dashed stroke as solid strokes, one a
        dash; None when a subpath is curved or has too many dashes."""
        import pikepdf
        pattern, phase = st.dash
        if len(pattern) % 2:
            pattern = pattern * 2               # an odd array: on and off swap each round
        total = sum(pattern)
        if total <= 0:
            return None
        out: list[Op] = [([], "q"), ([pikepdf.Array([]), 0], "d")]
        for sub in _subpaths(path):
            pts = _straight(sub)
            if pts is None:
                return None
            # the pattern runs on along the subpath, from the phase
            pos = phase % total
            i = 0
            while pos >= pattern[i]:
                pos -= pattern[i]
                i = (i + 1) % len(pattern)
            left = pattern[i] - pos
            count = 0
            for a, b in zip(pts, pts[1:]):
                seg = math.hypot(b[0] - a[0], b[1] - a[1])
                t = 0.0
                while t < seg:
                    step = min(left, seg - t)
                    if i % 2 == 0 and step > 0:
                        f0, f1 = t / seg, (t + step) / seg
                        p0 = (a[0] + f0 * (b[0] - a[0]), a[1] + f0 * (b[1] - a[1]))
                        p1 = (a[0] + f1 * (b[0] - a[0]), a[1] + f1 * (b[1] - a[1]))
                        out += _seg(p0, p1) + [([], "S")]
                        count += 1
                        if count > DASH_MAX:
                            return None
                    t += step
                    left -= step
                    if left <= 1e-9:
                        i = (i + 1) % len(pattern)
                        left = pattern[i]
        return out + [([], "Q")]

    def outline(self, path: list[Op], st: _State) -> list[Op] | None:
        """A straight stroke as the filled outline of each segment (a
        rectangle lw wide; square and round caps lengthen it by lw/2),
        filled in the stroke's colour; None when a subpath is curved or
        the stroke colour is not known."""
        if not st.stroke_colour and not _default_black(st):
            return None
        half = max(st.lw, 0.0) / 2
        if half == 0:
            return None
        out: list[Op] = [([], "q")] + (st.stroke_colour or [([0], "g")])
        for sub in _subpaths(path):
            pts = _straight(sub)
            if pts is None:
                return None
            closed = pts[0] == pts[-1] and len(pts) > 2
            last = len(pts) - 2
            for k, (a, b) in enumerate(zip(pts, pts[1:])):
                dx, dy = b[0] - a[0], b[1] - a[1]
                n = math.hypot(dx, dy)
                if n == 0:
                    continue
                ux, uy = dx / n, dy / n
                # (each end lengthened by lw/2 where it meets the next
                # segment, filling the wedge of the join - schumpeter-001's
                # ggplot2 lines notched at every vertex - and at the path's
                # ends by its cap)
                cap = half if st.cap in (1, 2) else 0.0
                ea = half if (k > 0 or closed) else cap
                eb = half if (k < last or closed) else cap
                a2 = (a[0] - ux * ea, a[1] - uy * ea)
                b2 = (b[0] + ux * eb, b[1] + uy * eb)
                px, py = -uy * half, ux * half
                corners = [(a2[0] + px, a2[1] + py), (b2[0] + px, b2[1] + py),
                           (b2[0] - px, b2[1] - py), (a2[0] - px, a2[1] - py)]
                out.append(([corners[0][0], corners[0][1]], "m"))
                out += [([x, y], "l") for x, y in corners[1:]]
                out += [([], "h"), ([], "f")]
        return out + [([], "Q")]

    def rounded(self, path: list[Op], st: _State) -> list[Op]:
        """The path's points rounded to ROUND_PT on the page."""
        inv = _inverse(st.ctm)
        if inv is None:
            return path

        def rnd(x: float, y: float) -> tuple[float, float]:
            px, py = _apply(st.ctm, x, y)
            px, py = round(px / ROUND_PT) * ROUND_PT, round(py / ROUND_PT) * ROUND_PT
            return _apply(inv, px, py)

        out: list[Op] = []
        for operands, op in path:
            nums = [_num(v) for v in operands]
            if op == "re":
                x, y, w, h = nums
                x0, y0 = rnd(x, y)
                x1, y1 = rnd(x + w, y + h)
                out.append(([x0, y0, x1 - x0, y1 - y0], "re"))
            elif nums:
                pts = [rnd(nums[i], nums[i + 1]) for i in range(0, len(nums), 2)]
                out.append(([v for p in pts for v in p], op))
            else:
                out.append((operands, op))
        return out

    def marker(self, path: list[Op], op: str, st: _State) -> list[Op]:
        """A small path (MARKER_PT or less across in user space) drawn from a
        form XObject: the same path from the same form."""
        box = _bbox(path)
        if box is None or max(box[2] - box[0], box[3] - box[1]) > MARKER_PT or not path:
            return path + [([], op)]
        content = _unparse(path + [([], op)])
        name = self.forms.get(content)
        if name is None:
            import pikepdf
            # (a margin of MARKER_PT and more: the line width may be set
            # outside the form that holds the path - matplotlib's markers -
            # and the box clips: mpl-twin-axes' marker edges cut)
            m = max(st.lw, 1.0) + MARKER_PT
            form = pikepdf.Stream(self.pdf, content)
            form["/Type"] = pikepdf.Name.XObject
            form["/Subtype"] = pikepdf.Name.Form
            form["/BBox"] = pikepdf.Array([box[0] - m, box[1] - m, box[2] + m, box[3] + m])
            name = f"{MARKER_FORM}{len(self.forms)}"
            self.forms[content] = name
            self.new_xobjects[name] = form
        import pikepdf
        return [([pikepdf.Name(name)], "Do")]

    # -- text ---------------------------------------------------------------
    def runs(self, ops: list[Op], font_bytes: int) -> list[Op]:
        """split-runs: each string shown in pieces cut where digits meet
        other characters, RUN_GAP thousandths of an em apart; split-words:
        in its words, WORD_GAP apart."""
        import pikepdf
        out: list[Op] = []
        nbytes = font_bytes

        def pieces(b: bytes) -> list[Op]:
            got: list[Op] = []
            # (fonts of one byte a code: in others 0x0020 may be a letter)
            words = self.habit == "split-words" and nbytes == 1
            if self.habit == "split-words" and not words:
                return [([pikepdf.String(b)], "Tj")]
            for k, part in enumerate(_words_of(b, nbytes) if words else _runs_of(b, nbytes)):
                if k:
                    got.append(([pikepdf.Array([-(WORD_GAP if words else RUN_GAP)])], "TJ"))
                if part:
                    got.append(([pikepdf.String(part)], "Tj"))
            return got
        for operands, op in ops:
            if op == "Tf":
                nbytes = self.fonts.get(str(operands[0]), 1)
            if op == "Tj" and operands:
                out += pieces(bytes(operands[0]))
            elif op == "TJ" and operands:
                for item in operands[0]:
                    if isinstance(item, pikepdf.String):
                        out += pieces(bytes(item))
                    else:
                        out.append(([pikepdf.Array([item])], "TJ"))
            else:
                out.append((operands, op))
        return out

    def text(self, ops: list[Op], font_bytes: int) -> list[Op]:
        if self.habit == "repeat-text":
            # (not markers set as glyphs: two would be two points, the
            # truth changed - rofpc-19's ZapfDingbats circles; a lone glyph
            # may be one too)
            used = {str(o[0]) for o, op in ops if op == "Tf" and o}
            shown = sum(len(bytes(o[0])) for o, op in ops if op in ("Tj", "'", '"') and o and hasattr(o[0], "__bytes__"))
            shown += sum(len(bytes(i)) for o, op in ops if op == "TJ" and o for i in o[0] if hasattr(i, "__bytes__")
                         and not isinstance(i, (int, float)))
            if used & self.marker_fonts or shown < 2:
                return ops
            return ops + ops
        if self.habit in ("split-runs", "split-words"):
            return self.runs(ops, font_bytes)
        if self.habit != "glyph-tj":
            return ops
        import pikepdf
        out: list[Op] = []
        nbytes = font_bytes
        for operands, op in ops:
            if op == "Tf":
                nbytes = self.fonts.get(str(operands[0]), 1)
            if op == "Tj" and operands:
                out += [([pikepdf.String(g)], "Tj") for g in _glyphs(bytes(operands[0]), nbytes)]
            elif op == "TJ" and operands:
                for item in operands[0]:
                    if isinstance(item, pikepdf.String):
                        out += [([pikepdf.String(g)], "Tj") for g in _glyphs(bytes(item), nbytes)]
                    else:
                        out.append(([pikepdf.Array([item])], "TJ"))
            else:
                out.append((operands, op))
        return out


def _polylines(path: list[Op]) -> list[list[tuple[float, float]]]:
    """A path's subpaths as polylines: curves flattened into CURVE_PIECES
    straight pieces, re as a closed rectangle, h back to the start."""
    out: list[list[tuple[float, float]]] = []
    cur: list[tuple[float, float]] = []
    for operands, op in path:
        v = [_num(x) for x in operands]
        if op == "m":
            if len(cur) > 1:
                out.append(cur)
            cur = [(v[0], v[1])]
        elif op == "re":
            if len(cur) > 1:
                out.append(cur)
            x, y, w, h = v
            out.append([(x, y), (x + w, y), (x + w, y + h), (x, y + h), (x, y)])
            cur = []
        elif op == "l" and cur:
            cur.append((v[0], v[1]))
        elif op in ("c", "v", "y") and cur:
            p0 = cur[-1]
            if op == "c":
                p1, p2, p3 = (v[0], v[1]), (v[2], v[3]), (v[4], v[5])
            elif op == "v":
                p1, p2, p3 = p0, (v[0], v[1]), (v[2], v[3])
            else:
                p1, p2, p3 = (v[0], v[1]), (v[2], v[3]), (v[2], v[3])
            for i in range(1, CURVE_PIECES + 1):
                t = i / CURVE_PIECES
                u = 1 - t
                cur.append((u ** 3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t ** 3 * p3[0],
                            u ** 3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t ** 3 * p3[1]))
        elif op == "h" and cur:
            cur.append(cur[0])
    if len(cur) > 1:
        out.append(cur)
    return out


def _dash_runs(line: list[tuple[float, float]],
               dash: tuple[list[float], float]) -> list[list[tuple[float, float]]] | None:
    """The dashes of a polyline under a dash pattern, each a polyline of
    its own; None past DASH_MAX dashes."""
    pattern, phase = dash
    if len(pattern) % 2:
        pattern = pattern * 2
    total = sum(pattern)
    if total <= 0:
        return [line]
    pos = phase % total
    i = 0
    while pos >= pattern[i]:
        pos -= pattern[i]
        i = (i + 1) % len(pattern)
    left = pattern[i] - pos
    runs: list[list[tuple[float, float]]] = []
    cur: list[tuple[float, float]] = [line[0]] if i % 2 == 0 else []
    for a, b in zip(line, line[1:]):
        seg = math.hypot(b[0] - a[0], b[1] - a[1])
        t = 0.0
        while t < seg:
            step = min(left, seg - t)
            t += step
            left -= step
            p = (a[0] + (b[0] - a[0]) * t / seg, a[1] + (b[1] - a[1]) * t / seg)
            if i % 2 == 0:
                cur.append(p)
            if left <= 1e-9:
                if i % 2 == 0 and len(cur) > 1:
                    runs.append(cur)
                    if len(runs) > DASH_MAX:
                        return None
                i = (i + 1) % len(pattern)
                left = pattern[i]
                cur = [p] if i % 2 == 0 else []
    if len(cur) > 1:
        runs.append(cur)
    return runs


def _runs_of(b: bytes, n: int) -> list[bytes]:
    """A string's pieces, cut where a number (digits, a decimal point or
    comma) meets another character (character codes as their bytes: n
    bytes a code)."""
    codes = _glyphs(b, n)
    out: list[bytes] = []
    prev = False
    for c in codes:
        last = c[-1] if c and all(x == 0 for x in c[:-1]) else -1
        digit = 0x30 <= last <= 0x39 or last in (0x2E, 0x2C)      # (a number's point or comma stays in it)
        if out and digit == prev:
            out[-1] += c
        else:
            out.append(c)
        prev = digit
    return out


def _words_of(b: bytes, n: int) -> list[bytes]:
    """A string's words, cut at its spaces (n bytes a character code)."""
    out = [b""]
    for c in _glyphs(b, n):
        if c[-1:] == b" " and not any(c[:-1]):
            out.append(b"")
        else:
            out[-1] += c
    return out


def _glyphs(b: bytes, n: int) -> list[bytes]:
    return [b[i:i + n] for i in range(0, len(b), n)] if b else [b]


def _default_black(st: _State) -> bool:
    """The stroke colour never set: black."""
    return not st.stroke_colour


def _marker_fonts(res: Any) -> set[str]:
    """The fonts of a resource dictionary whose glyphs are markers:
    dingbat and pi fonts (by /BaseFont)."""
    out: set[str] = set()
    fonts = res.get("/Font") if res is not None else None
    if fonts is None:
        return out
    for name, f in fonts.items():
        try:
            base = str(f.get("/BaseFont", ""))
        except AttributeError:
            continue
        if any(w in base for w in MARKER_FONT_WORDS):
            out.add(str(name))
    return out


def _font_bytes(res: Any) -> dict[str, int]:
    """Bytes a character code for each font of a resource dictionary: 2
    for composite (Type0) fonts, else 1."""
    out: dict[str, int] = {}
    fonts = res.get("/Font") if res is not None else None
    if fonts is None:
        return out
    for name, f in fonts.items():
        try:
            out[str(name)] = 2 if f.get("/Subtype") == "/Type0" else 1
        except AttributeError:
            continue
    return out


def _rewrite_forms(rw: Rewriter, res: Any, seen: set[tuple[int, int]]) -> None:
    """The form XObjects of a resource dictionary rewritten, and theirs."""
    import pikepdf
    xobjs = res.get("/XObject") if res is not None else None
    if xobjs is None:
        return
    for name, x in list(xobjs.items()):
        # (not the marker forms made here: added to the resources of the
        # forms that use them, they were rewritten into drawing
        # themselves - schumpeter-001's markers gone)
        if str(name).startswith(MARKER_FORM) or not isinstance(x, pikepdf.Stream) or x.get("/Subtype") != "/Form":
            continue
        key = x.objgen
        if key in seen and key != (0, 0):
            continue
        seen.add(key)
        fres = x.get("/Resources")
        rw.fonts = _font_bytes(fres)
        rw.marker_fonts = _marker_fonts(fres)
        x.write(_unparse(rw.stream(_ops(x), page_space=False)))
        _add_xobjects(rw, x)
        _rewrite_forms(rw, fres, seen)


def _add_xobjects(rw: Rewriter, owner: Any) -> None:
    """The marker forms made so far added to a page's or form's resources."""
    import pikepdf
    if not rw.new_xobjects:
        return
    if "/Resources" not in owner:
        owner["/Resources"] = pikepdf.Dictionary()
    res = owner["/Resources"]
    if "/XObject" not in res:
        res["/XObject"] = pikepdf.Dictionary()
    for name, form in rw.new_xobjects.items():
        res["/XObject"][name] = form


def no_tounicode(pdf: Any) -> None:
    """Every font's /ToUnicode removed."""
    for page in pdf.pages:
        for _, f in (page.Resources.get("/Font") or {}).items():  # noqa: PERF102 - pikepdf 9 has no values()
            if "/ToUnicode" in f:
                del f["/ToUnicode"]
            for d in f.get("/DescendantFonts") or []:
                if "/ToUnicode" in d:
                    del d["/ToUnicode"]


def rewrite(src: str, dst: str, names: list[str]) -> None:
    """`src` with the habits `names` put in, one after another, saved to
    `dst`."""
    import pikepdf
    with pikepdf.open(src) as pdf:
        for h in names:
            if h not in HABITS:
                raise ValueError("no habit " + h)
            if h == "no-tounicode":
                no_tounicode(pdf)
                continue
            seen: set[tuple[int, int]] = set()
            # (one rewriter for the document: pages may share a resource
            # dictionary, and marker forms named afresh on each page
            # replaced each other - mpl-twin-axes' three pages)
            rw = Rewriter(pdf, h)
            for page in pdf.pages:
                res = page.obj.get("/Resources")
                if h != "round-coords":
                    _rewrite_forms(rw, res, seen)
                rw.fonts = _font_bytes(res)
                rw.marker_fonts = _marker_fonts(res)
                page.contents_coalesce()
                ops = _ops(page)
                page.obj.Contents = pdf.make_stream(_unparse(rw.stream(ops, page_space=True)))
                _add_xobjects(rw, page.obj)
        pdf.save(dst)
