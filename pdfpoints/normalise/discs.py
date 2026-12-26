"""Discs drawn in pieces: a disc filled as a fan of thin triangles, or
painted as rows of pixel-thin strokes (converters, transparency
flattening), redrawn as one filled circle before anything else looks at
the drawing.
"""

from __future__ import annotations

from ..geometry import bbox_of, exact_sum, is_polygon, polygon_area, union_box, vertices
from ..model import Box, Path, Point
from ..shapes import disc_subpath
from ..spatial import PointGrid

_STRIP_PIECE_MIN_CORNERS = 3  # a strip piece has 3 to 5 corners
_STRIP_PIECE_MAX_CORNERS = 5  # (the most corners of a strip piece)
_STRIP_PIECE_MAX_PT = 8       # and is at most 8 pt
_STRIP_PIECES_MIN = 6         # a disc is a run of 6 or more pieces
_DISC_ROUND = 0.7             # about round: its sides 0.7 of each other or more
_DISC_AREA_MIN = 0.6          # its area 0.6 to 0.92 of its box (a disc fills pi/4)
_DISC_AREA_MAX = 0.92         # (a square of two triangles fills its box)


def strip_discs_as_paths(paths: list[Path]) -> list[Path]:
    """Discs filled as a fan of thin triangles (a 20-gon cut into vertical
    strips, seen in a probability textbook's plots): a run of small filled
    triangles of one colour, painted one after another and touching, whose
    box is about square and whose area is about that of the disc in it
    (pi/4 of the box; a square of two triangles fills its box) is one filled
    circle.  Returns the paths with each such run replaced by one path: a
    filled polygon round the disc, in the first piece's place, its
    classification (a circle, the run's box's centre and larger side) set
    on it, and "rebuilt": "strip disc" (no glyph: outlined_text passes it
    by).  The pieces are gone from the drawing, for every later step."""
    discs = _strip_disc_runs(paths)
    if not discs:
        return paths
    first_of: dict[int, Path] = {}
    gone: set[int] = set()
    for run, (cx, cy, size, w, h) in discs:
        first: Path = run[0][0]
        sp = disc_subpath(cx, cy, size, w, h)
        disc = first.replace(subpaths=[sp], fill=True, stroke=False, rebuilt="strip disc")
        first_of[first.idx] = disc
        gone.update(p.idx for p, _, _ in run)
    return [first_of.get(p.idx, p) for p in paths if p.idx not in gone or p.idx in first_of]


def _strip_disc_runs(paths: list[Path]) -> list[tuple[list[tuple[Path, list[Point], Box]], tuple[float, float, float, float, float]]]:
    """[(run of (path, vertices, box), (cx, cy, size, width, height))] of
    the strip discs (strip_discs_as_paths)."""
    cur: list[tuple[Path, list[Point], Box]]
    runs, cur = [], []
    box: Box | None = None             # (the run's union so far: set while cur is not empty)
    for p in paths:
        piece = None
        if p.fill and not p.stroke and len(p.subpaths) == 1:
            sp = p.subpaths[0]
            if is_polygon(sp):
                v = vertices(sp)
                b = bbox_of(v)
                if _STRIP_PIECE_MIN_CORNERS <= len(v) <= _STRIP_PIECE_MAX_CORNERS and max(b[2] - b[0], b[3] - b[1]) <= _STRIP_PIECE_MAX_PT:
                    piece = (p, v, b)
        if piece and cur and box is not None and cur[-1][0].idx == piece[0].idx - 1 and \
                cur[-1][0].fill_rgb == piece[0].fill_rgb and _touch(box, piece[2]):
            cur.append(piece)
            pb = piece[2]
            box = (min(box[0], pb[0]), min(box[1], pb[1]), max(box[2], pb[2]), max(box[3], pb[3]))
            if _is_cap_box(piece[2]) and not all(_is_cap_box(b) for _, _, b in cur):
                # a flat end piece after the disc's body closes it: the
                # next disc, touching or overlapping it, starts afresh
                # (prob-book-171's 2 000 dots, crowded, began and ended
                # with a sliver of no width)
                if len(cur) >= _STRIP_PIECES_MIN:
                    runs.append(cur)
                cur, box = [], None
            continue
        if len(cur) >= _STRIP_PIECES_MIN:
            runs.append(cur)
        cur = [piece] if piece else []
        box = piece[2] if piece else None
    if len(cur) >= _STRIP_PIECES_MIN:
        runs.append(cur)
    discs = []
    for run in runs:
        x0, y0, x1, y1 = union_box(b for _, _, b in run)
        w, h = x1 - x0, y1 - y0
        # (about round: prob-book-171's dots are 3.3 x 4.4 pt, their page
        # printed to PDF at unequal scales)
        if min(w, h) <= 0 or min(w, h) < _DISC_ROUND * max(w, h):
            continue
        area = exact_sum(abs(polygon_area(v)) for _, v, _ in run)
        if not _DISC_AREA_MIN * w * h <= area <= _DISC_AREA_MAX * w * h:
            continue
        discs.append((run, ((x0 + x1) / 2, (y0 + y1) / 2, max(w, h), w, h)))
    return discs


_ROW_WIDTH_PT = 0.2        # a pixel row: a stroke 0.2 pt wide or thinner (2021-GPCE_Gabriela-010: 0.138)
_ROW_PIECE_MAX_PT = 8      # of one segment, its box at most 8 pt
_ROW_STEP_LO = 0.1         # rows of a block: each the next pixel down, 0.1 to 3 line widths below (2021-GPCE_Gabriela-010: 0.32)
_ROW_STEP_HI = 3.0
_ROW_ROWS_MIN = 6          # a disc of rows: 6 rows or more
_HALF_LO = 0.35            # half a disc: 0.35 to 0.65 as tall as wide
_HALF_HI = 0.65
_HALF_SAME = 0.3           # two halves of one disc: centres within 0.3 of its width


def pixel_discs_as_paths(paths: list[Path]) -> list[Path]:
    """Discs painted as rows of pixels (2021-GPCE_Gabriela-010: each round
    marker of a figure traced from a bitmap is 19 horizontal strokes 0.14
    pt wide, one per pixel row from the top down, then its outline in
    single-pixel steps - some 60 paths a marker): a block of six or more
    consecutive one-segment horizontal strokes of one colour, each no
    wider than 0.2 pt, each the next row down (0.1 to 3 line widths
    below the last), whose box is about square and whose rows fill about
    the area of the disc in it (strip discs' limits), is one filled
    circle.  The tiny strokes after it up to the next block, within its
    box (grown by two rows), are its outline and go too.  Returns the
    paths with each such marker replaced by one path, as
    strip_discs_as_paths does."""
    marks = _pixel_disc_runs(paths)
    if not marks:
        return paths
    first_of: dict[int, Path] = {}
    gone: set[int] = set()
    for run, (cx, cy, size, w, h) in marks:
        first = run[0]
        sp = disc_subpath(cx, cy, size, w, h)
        disc = first.replace(subpaths=[sp], fill=True, stroke=False, fill_rgb=first.stroke_rgb,
                             rebuilt="pixel disc")
        first_of[first.idx] = disc
        gone.update(p.idx for p in run)
    return [first_of.get(p.idx, p) for p in paths if p.idx not in gone or p.idx in first_of]


def _pixel_piece(p: Path) -> Box | None:
    """The box of a pixel stroke (pixel_discs_as_paths), or None."""
    if not p.stroke or p.fill or len(p.subpaths) != 1 or _line_width(p) > _ROW_WIDTH_PT:
        return None
    sp = p.subpaths[0]
    if len(sp.segs) != 1 or sp.segs.has_curves():
        return None
    b = bbox_of([sp.start, sp.segs[0][-1]])
    return b if max(b[2] - b[0], b[3] - b[1]) <= _ROW_PIECE_MAX_PT else None


def _line_width(p: Path) -> float:
    """A stroke's line width (pt; 1 when not known)."""
    return 1.0 if p.line_width is None else p.line_width


def _pixel_disc_runs(paths: list[Path]) -> list[tuple[list[Path], tuple[float, float, float, float, float]]]:
    """[(paths of a marker, (cx, cy, size, width, height))] of the discs
    painted as pixel rows (pixel_discs_as_paths)."""
    out: list[tuple[list[Path], tuple[float, float, float, float, float]]] = []
    halves: set[int] = set()
    n = len(paths)
    i = 0
    while i < n:
        b = _pixel_piece(paths[i])
        if b is None or b[3] - b[1] > 1e-6:
            i += 1
            continue
        # a block of rows, each the next one down
        rgb, wd = paths[i].stroke_rgb, _line_width(paths[i])
        rows = [(paths[i], b)]
        j = i + 1
        while j < n:
            q = paths[j]
            bq = _pixel_piece(q)
            if bq is None or q.stroke_rgb != rgb or q.idx != rows[-1][0].idx + 1 or bq[3] - bq[1] > 1e-6:
                break
            dy = rows[-1][1][1] - bq[1]
            pb = rows[-1][1]
            if not _ROW_STEP_LO * wd <= dy <= _ROW_STEP_HI * max(wd, 1e-3) or bq[0] > pb[2] or pb[0] > bq[2]:
                break                   # (not the next row down, or not under the last one)
            rows.append((q, bq))
            j += 1
        if len(rows) < _ROW_ROWS_MIN:
            i = max(i + 1, j)
            continue
        x0, y0, x1, y1 = union_box(bb for _, bb in rows)
        w, h = x1 - x0, y1 - y0
        step = h / (len(rows) - 1)
        area = exact_sum(bb[2] - bb[0] for _, bb in rows) * step
        h += step                       # (each row stands for a pixel row)
        cy = (y0 + y1) / 2
        if min(w, h) <= 0 or not _DISC_AREA_MIN * w * h <= area <= _DISC_AREA_MAX * w * h:
            i = j
            continue
        if min(w, h) < _DISC_ROUND * max(w, h):
            # half a disc, the rest under the next marker (markers along a
            # flat line, 0.8 pt apart and 0.83 pt wide): its widest row,
            # at one end, is the disc's middle
            widths = [bb[2] - bb[0] for _, bb in rows]
            top = widths[0] >= max(widths) - 2 * step
            bottom = widths[-1] >= max(widths) - 2 * step
            if not (_HALF_LO * w <= h <= _HALF_HI * w) or top == bottom:
                i = j
                continue
            cy = rows[0][1][1] if top else rows[-1][1][1]
            h = w
            halves.add(len(out))
        # its outline: the tiny strokes of its colour after it, inside its box
        run = [p for p, _ in rows]
        grow = 2 * step
        while j < n:
            q = paths[j]
            bq = _pixel_piece(q)
            if bq is None or q.stroke_rgb != rgb or q.idx != run[-1].idx + 1 or \
                    not (x0 - grow <= bq[0] and bq[2] <= x1 + grow and y0 - grow <= bq[1] and bq[3] <= y1 + grow):
                break
            # (the next marker's first row: a block starting)
            if bq[3] - bq[1] <= 1e-6 and bq[2] - bq[0] > 0 and j + 1 < n and \
                    (nb := _pixel_piece(paths[j + 1])) is not None and nb[3] - nb[1] <= 1e-6 and \
                    _ROW_STEP_LO * wd <= bq[1] - nb[1] <= _ROW_STEP_HI * max(wd, 1e-3):
                break
            run.append(q)
            j += 1
        out.append((run, ((x0 + x1) / 2, cy, max(w, h), w, h)))
        i = j
    if not halves:
        return out
    # (half a disc on another disc's place - two halves of one marker, or
    # the part left showing of a copy drawn under it: 2021-GPCE_Gabriela-
    # 010's NOTLB series - is part of that marker)
    grid: PointGrid[int] = PointGrid(1.0)
    for k, (_run, c) in enumerate(out):
        grid.add(k, c[0], c[1])
    joined: dict[int, int] = {}
    for k in sorted(halves):
        _run, (cx, cy, size, _w, _h) = out[k]
        rgb = out[k][0][0].stroke_rgb
        for o in sorted(grid.near(cx, cy)):
            if o != k and joined.get(o) != k and o not in joined and out[o][0][0].stroke_rgb == rgb and \
                    abs(out[o][1][0] - cx) <= _HALF_SAME * size and abs(out[o][1][1] - cy) <= _HALF_SAME * size:
                joined[k] = o
                break
    for k, o in joined.items():
        out[o][0].extend(out[k][0])
    return [x for k, x in enumerate(out) if k not in joined]


def _is_cap_box(b: Box, tol: float = 0.01) -> bool:
    """A piece of no width or no height (its box `b`): a strip disc's end."""
    return b[2] - b[0] <= tol or b[3] - b[1] <= tol


def _touch(a: Box, b: Box, tol: float = 0.05) -> bool:
    return a[0] - tol <= b[2] and b[0] - tol <= a[2] and a[1] - tol <= b[3] and b[1] - tol <= a[3]
