"""What is hidden: text and glyph outlines painted over by a later opaque
rectangle or image.  Authors "edit" labels by covering them with a white
box and writing new text on top (Excel graphs whose values beyond an axis
break were changed this way); reading the covered text as well would give
two labels at one tick, or labels the reader never sees.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import TYPE_CHECKING

from ..geometry import (
    height,
    path_bbox,
    rect_area,
    rect_of,
    width,
)
from ..model import Box, Drawn, Path, Picture, Text
from ..read.images import read_image

if TYPE_CHECKING:
    from ..page import Page


_COVER_MIN_PT = 0.5  # a cover is over 0.5 pt each way


# an opaque rectangle or image painted over what was drawn before it: (bbox, its drawing step)
Cover = tuple[Box, int]


def cover_rects(paths: list[Path], images: list[tuple]) -> list[Cover]:
    """Opaque rectangles and images: [(bbox, drawing step)].  Images drawn
    with a mask (a translucent watermark) are not in `images`: they hide
    nothing.  Boxes under 0.5 pt across are rules, not covers.  A box hides
    only what lies within its clipping box (2305.15675v1-015: the bars of a
    log-scale histogram run down to y = -13 826, clipped to the plot, over
    the x tick labels below it)."""
    covers = [(b, i) for b, i in images]
    for p in paths:
        if p.fill and p.opaque:
            for sp in p.subpaths:
                b = rect_of(sp)
                # (and within its form's box: 3832783.3834484-004's white
                # page boxes, each in a form showing one chart of three)
                for clip in (p.clip, p.draw.form_box):
                    if b and clip:
                        b = (max(b[0], clip[0]), max(b[1], clip[1]), min(b[2], clip[2]), min(b[3], clip[3]))
                if b and width(b) > _COVER_MIN_PT and height(b) > _COVER_MIN_PT:
                    covers.append((b, p.idx))
    return covers


_COVER_CELL_PT = 20.0  # covers filed in cells of 20 pt


class CoverIndex:
    """Which covers (painted after drawing step `idx`) hold a point: a grid
    of 20 pt cells, since a page may hold thousands of glyphs and boxes."""
    MAX_CELLS = 10000                 # bigger covers are checked one by one

    def __init__(self, covers: Sequence[Cover], cell: float = _COVER_CELL_PT) -> None:
        self.cell, self.grid, self.big = cell, {}, []
        for b, i in covers:
            nx = int(b[2] // cell) - int(b[0] // cell) + 1
            ny = int(b[3] // cell) - int(b[1] // cell) + 1
            if nx * ny > self.MAX_CELLS:  # e.g. a degenerate box 10^9 points wide
                self.big.append((b, i))
                continue
            for gx in range(int(b[0] // cell), int(b[2] // cell) + 1):
                for gy in range(int(b[1] // cell), int(b[3] // cell) + 1):
                    self.grid.setdefault((gx, gy), []).append((b, i))

    def over(self, x: float, y: float, idx: int) -> list[int]:
        cands = self.grid.get((int(x // self.cell), int(y // self.cell)), ())
        return [i for b, i in (list(cands) + self.big if self.big else cands)
                if i > idx and b[0] <= x <= b[2] and b[1] <= y <= b[3]]


_GLYPH_GAP_EMS = 0.15  # glyphs of one run within 0.15 em
_SHOWN_SAMPLES = 5     # a glyph's box sampled 5 x 5 in a picture over it
_SHOWN_INK = 0.25      # a pixel within 0.25 (mean channel difference) of the text's colour is its ink
_SHOWN_CONTRAST = 0.3  # and the box's pixels differ by 0.3 or more in brightness


class _ShownGlyphs:
    """Pictures painted over text that show the text themselves: the
    flattened transparency of an Acrobat or Illustrator export, a region of
    the page drawn again as pixels, its labels included (Flexible-learning-
    002: the pictures where orange circles overlap took in the "0" and the
    "5" of "500" under panel A, still printed under them as text)."""

    def __init__(self, pictures: Sequence[Picture], covers: Sequence[Cover]) -> None:
        boxes = {tuple(round(v, 2) for v in b): i for b, i in covers}
        self.by_idx: dict[int, Picture] = {}
        for pic in pictures:
            i = boxes.get(tuple(round(v, 2) for v in pic["box"]))
            if i is not None:
                self.by_idx[i] = pic
        self.pixels: dict[int, tuple | None] = {}

    def shows(self, idx: int, glyph: tuple, up: tuple[float, float], rgb: tuple | None) -> bool:
        """Does cover `idx`, a picture, show ink of the text's colour where
        the glyph lies (its box sampled), among lighter pixels?"""
        pic = self.by_idx.get(idx)
        if pic is None:
            return False
        if idx not in self.pixels:
            self.pixels[idx] = read_image(pic["xobj"])
        img = self.pixels[idx]
        if img is None:
            return False
        w, h, px = img[0], img[1], img[2]
        a, b, c, d, e, f = pic["ctm"]
        det = a * d - b * c
        if abs(det) < 1e-12:
            return False
        ink = tuple(rgb) if rgb else (0.0, 0.0, 0.0)
        _c, p0, p1 = glyph
        n = _SHOWN_SAMPLES
        seen, dark = [], False
        for i in range(n):
            for j in range(n):
                s, t = (i + 0.5) / n, (j + 0.5) / n
                x = p0[0] + s * (p1[0] - p0[0]) + t * up[0]
                y = p0[1] + s * (p1[1] - p0[1]) + t * up[1]
                # (page to image space: the unit square, rows top down)
                u = (d * (x - e) - c * (y - f)) / det
                v = (-b * (x - e) + a * (y - f)) / det
                if not (0 <= u < 1 and 0 <= v < 1):
                    continue
                q = px[int((1 - v) * h) * w + int(u * w)] if int((1 - v) * h) < h else None
                if q is None:
                    continue
                seen.append(sum(q) / 3)
                if sum(abs(q[k] - ink[k]) for k in range(3)) / 3 <= _SHOWN_INK:
                    dark = True
        return dark and bool(seen) and max(seen) - min(seen) >= _SHOWN_CONTRAST


def drop_hidden_glyphs(texts: list[Text], covers: list[tuple], *, page: Page,
                       pictures: Sequence[Picture] = ()) -> list[Text]:
    """Remove glyphs painted over by a later cover (see cover_rects).  The
    covers that hide text are noted in page.text_facts.hiding_paths: they are boxes,
    not square markers.  A text partly hidden keeps its visible runs of
    glyphs, split into words.  A glyph under pictures that show it again
    (_ShownGlyphs: flattened transparency) is not hidden."""
    if not covers:
        return texts
    last = max(i for _, i in covers)
    ix = CoverIndex(covers)
    shown = _ShownGlyphs(pictures, covers) if pictures else None
    out: list[Text] = []
    for t in texts:
        if t["idx"] > last:
            out.append(t)
            continue
        ux, uy = t["up"]
        keep = []
        for _c, a, e in t["glyphs"]:
            cx = (a[0] + e[0]) / 2 + 0.5 * ux
            cy = (a[1] + e[1]) / 2 + 0.5 * uy
            hid = ix.over(cx, cy, t["idx"])
            if hid and shown is not None and all(shown.shows(i, (_c, a, e), (ux, uy), t.get("rgb")) for i in hid):
                hid = []
            page.text_facts.hiding_paths.update(hid)
            keep.append(not hid)
        if all(keep):
            out.append(t)
            continue
        # rebuild the visible runs of glyphs as separate texts
        runs, cur = [], []
        for g, k in zip(t["glyphs"], keep):
            if k:
                cur.append(g)
            elif cur:
                runs.append(cur)
                cur = []
        if cur:
            runs.append(cur)
        em = t["size"] or 1.0
        for run in runs:
            # split at word gaps too: the remains of a list of labels
            words, w = [], [run[0]]
            for g0, g1 in zip(run, run[1:]):
                if math.hypot(g1[1][0] - g0[2][0], g1[1][1] - g0[2][1]) > _GLYPH_GAP_EMS * em:
                    words.append(w)
                    w = []
                w.append(g1)
            words.append(w)
            for w in words:
                txt = "".join(c for c, _, _ in w).strip()
                if txt:
                    out.append({**t, "text": txt, "p0": w[0][1], "p1": w[-1][2], "glyphs": w})
    return out


_WINDOW_SLACK_PT = 0.5  # a path outside its form window by 0.5 pt is not seen
_WINDOW_HIDDEN = 0.25   # a window hiding a quarter of what it draws or more (3030207.3030221-007: half; ESEUR-intro: 11% at most)
_WINDOW_SHEET = 2.0     # a form twice its window's area or more is seen through it (3030207.3030221-007: 6.9 times)


def drop_hidden_paths(paths: list[Path]) -> list[Path]:
    """Remove the paths of a drawing placed several times, each time
    through a window: forms with the same content but different boxes,
    each showing a part of it.  A path of such a form lying wholly outside
    the form's box (by more than 0.5 pt) is not seen.  3832783.3834484-004
    places one drawing of three Excel charts in three forms, each form's
    box showing one chart; read whole, each chart came three times,
    shifted, and no graph was found.  So too, for a form drawing a sheet
    at least twice the size of the window of an outer form it is drawn in,
    the paths outside the window when a quarter or more of its paths are
    (3030207.3030221-007: each of four Excel tables drawn as the whole
    sheet, its own copy, in a window onto one table, half its paths
    outside; hidden copies of the others showed as heat maps over and
    beside it; ESEUR-intro's cropped R pages keep their lines past the
    crop, 11% of their paths at most).  Paths of other forms
    outside their boxes stay: marks clipped out of view are reported
    (plus-symbols-log-axes, ESEUR-intro)."""
    boxes = {}
    for p in paths:
        fk, fb = p.draw.form_key, p.draw.form_box
        if fk and fb:
            boxes.setdefault(fk, set()).add(tuple(round(v, 1) for v in fb))
    windowed = {k for k, v in boxes.items() if len(v) >= 2}

    def through_window(d: Drawn) -> bool:
        """Is the drawing a form within a window much smaller than it (its
        own box twice the window's area or more)?"""
        f, sh = d.form_box, d.sheet
        return f is not None and sh is not None and rect_area(sh) >= _WINDOW_SHEET * rect_area(f)
    if not windowed and not any(through_window(p.draw) for p in paths):
        return paths

    def outside(p: Path, f: Box) -> bool:
        b = path_bbox(p)
        return b[0] > f[2] + _WINDOW_SLACK_PT or b[2] < f[0] - _WINDOW_SLACK_PT or \
            b[1] > f[3] + _WINDOW_SLACK_PT or b[3] < f[1] - _WINDOW_SLACK_PT

    # (through a window onto a larger sheet, what lies outside is hidden
    # when a quarter of what the window draws or more lies outside it - a
    # window onto a larger drawing, 3030207.3030221-007's Excel sheets, each
    # window showing one of their tables, half their paths outside; a
    # sheet's own marks beyond its crop are kept: ESEUR-intro's R pages,
    # cropped, at most 11% of their paths past the crop)
    count: dict[Box, list[int]] = {}
    for p in paths:
        f = p.draw.form_box
        if through_window(p.draw) and f and p.subpaths:
            c = count.setdefault(f, [0, 0])
            c[0] += 1
            c[1] += outside(p, f)
    hiding = {f for f, (n, o) in count.items() if o >= _WINDOW_HIDDEN * n}
    out = []
    for p in paths:
        f = p.draw.form_box
        if f in hiding and p.draw.form_key not in windowed and p.subpaths:
            if not outside(p, f):
                out.append(p)
            continue
        if p.draw.form_key in windowed and f and p.subpaths:
            b = path_bbox(p)
            if b[0] > f[2] + _WINDOW_SLACK_PT or b[2] < f[0] - _WINDOW_SLACK_PT or b[1] > f[3] + _WINDOW_SLACK_PT or b[3] < f[1] - _WINDOW_SLACK_PT:
                continue
        out.append(p)
    return out


_CLIP_SLACK_PT = 0.5  # text inside its clip within 0.5 pt


def drop_clipped_texts(texts: list[Text]) -> list[Text]:
    """Text whose middle lies outside its clipping box or the /BBox of the
    form drawing it (by more than 0.5 pt) is not seen: a figure included
    with its edges trimmed off keeps them in the file (Sovinsky-paper-017: the Stata figure, printed to PDF
    with its first caption "Figure 4: ...", clipped to the graph in the
    paper, whose caption reads "Figure 5: ...").  A raw text is seen when
    its start or the middle of its run of glyphs (from its start to its
    end, half its height up) is inside: boxer 45 draws each label in a form
    whose box, in whole points, starts up to 0.6 pt after the text does -
    its start outside, all its glyphs seen; a full stop clipped to its own
    dot keeps its start inside (978-3-031-36060-2_2-006's "2.00B")."""
    out = []

    def inside(x: float, y: float, c: Box | None) -> bool:
        return c is None or (c[0] - _CLIP_SLACK_PT <= x <= c[2] + _CLIP_SLACK_PT and
                             c[1] - _CLIP_SLACK_PT <= y <= c[3] + _CLIP_SLACK_PT)
    for t in texts:
        places = [t["center"]] if "center" in t else [t["p0"]]
        if "center" not in t and t.get("p1") is not None and t.get("up") is not None:
            places.append(((t["p0"][0] + t["p1"][0] + t["up"][0]) / 2, (t["p0"][1] + t["p1"][1] + t["up"][1]) / 2))
        clips = (t.get("clip"), t.get("form_box"))
        if any(all(inside(x, y, c) for c in clips) for x, y in places):
            out.append(t)
    return out



from typing import TYPE_CHECKING

from ..geometry import bbox_of

if TYPE_CHECKING:
    from ..page import Page


_HALO_REACH_EMS = 0.3   # a halo within 0.3 of the text's size past its box (and its line width)
_HALO_COVER_W = 0.6     # covering 60% of the text's width or more
_HALO_COVER_H = 0.5     # and half its size up


def drop_text_halos(paths: list[Path], texts: list[Text]) -> list[Path]:
    """Paths only stroked, lying over a text (their box's middle inside the
    text's box, the whole within 0.3 of its size and the line width past
    it) and covering it (60% of its width, half its size up), are the
    text's glyphs outlined again - a halo round white numbers
    set on bars (3674805.3686691-005: the counts over its bars, each also
    drawn as grey strokes, were read as open triangles and circles, and
    the charts as marker charts)."""
    boxes = []
    for t in texts:
        # (letters or digits: marker characters set as text, "●", with
        # circles stroked over them are points - Seongmin-PhD-044)
        if not any(ch.isalnum() for ch in t.get("text") or "") or not t.get("size"):
            continue
        # (the text's box from its baseline's ends and its up direction:
        # 0.25 of its size below the baseline to its size above)
        (ax, ay), (bx, by) = t["p0"], t["p1"]
        ux, uy = t.get("up") or (0.0, 1.0)
        n = math.hypot(ux, uy) or 1.0
        ux, uy, s = ux / n, uy / n, t["size"]
        pts = [(x + ux * k * s, y + uy * k * s) for x, y in ((ax, ay), (bx, by)) for k in (-0.25, 1.0)]
        boxes.append((bbox_of(pts), s))
    if not boxes:
        return paths
    out = []
    for p in paths:
        if p.fill or not p.stroke or not p.subpaths:
            out.append(p)
            continue
        x0, y0, x1, y1 = path_bbox(p)
        cx, cy = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
        st = p.style
        lw = (st[0] or 0.0) * (p.draw.scale or 1.0) if st else 0.0
        halo = False
        for b, size in boxes:
            r = _HALO_REACH_EMS * size + lw
            # (and covering the text: most of its width, half its height -
            # not a tick mark or a small marker beside a tick label)
            if b[0] <= cx <= b[2] and b[1] <= cy <= b[3] and \
                    b[0] - r <= x0 and x1 <= b[2] + r and b[1] - r <= y0 and y1 <= b[3] + r and \
                    x1 - x0 >= _HALO_COVER_W * (width(b)) and y1 - y0 >= _HALO_COVER_H * size:
                halo = True
                break
        if not halo:
            out.append(p)
    return out


_REPEAT_EMS = 0.1  # a text drawn again within 0.1 of a font size is a repeat


def drop_repeated_texts(texts: list[Text]) -> list[Text]:
    """Copies of a text drawn again on (nearly) the same spot - same
    string, font, size and colour, its start within a tenth of its size -
    are one text (Mohamed_Rakha_PhD-072: each of ggplot's four quadrant
    labels drawn 25 776 times, once per data row, 0.01 - 0.04 pt apart;
    103 133 texts made the page take minutes).  Keeps the first."""
    kept, seen = [], {}
    for t in texts:
        s = max(t["size"], 1e-6)
        key = (t["text"], t.get("font"), round(s, 2), t.get("rgb"))
        x, y = t["p0"]
        cell = (round(x / s), round(y / s))
        near = seen.setdefault(key, {})
        if any(abs(x - qx) <= _REPEAT_EMS * s and abs(y - qy) <= _REPEAT_EMS * s
               for dx in (-1, 0, 1) for dy in (-1, 0, 1)
               for qx, qy in near.get((cell[0] + dx, cell[1] + dy), ())):
            continue
        near.setdefault(cell, []).append((x, y))
        kept.append(t)
    return kept
