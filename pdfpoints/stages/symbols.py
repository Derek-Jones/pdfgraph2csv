"""Finding a page's marker symbols: FIND_RULES before the graphs are
described, GRAPH_RULES once they are known.
"""

from __future__ import annotations

from ..colours import is_coloured
from ..geometry import distinct_places, inside_rect, steps_between, vertices
from ..marks.filters import (
    add_dash_markers,
    drop_arrowheads,
    drop_box_dashes,
    drop_broken_copies,
    drop_canvas_ends,
    drop_caption_marks,
    drop_corner_ticks,
    drop_covered_bits,
    drop_diagram_icons,
    drop_dotted_outlines,
    drop_far_symbols,
    drop_foreign_crowds,
    drop_grid_crossings,
    drop_hidden_dots,
    drop_highlight_boxes,
    drop_key_backgrounds,
    drop_lone_turned,
    drop_marker_faces,
    drop_marker_halos,
    drop_outline_rings,
    drop_outlines_of_fills,
    drop_pattern_dashes,
    drop_plot_backgrounds,
    drop_rule_joints,
    drop_sample_dashes,
    drop_side_ticks,
    drop_specks,
    drop_symbols_in_prose,
    fill_circles_under_dots,
    mark_big_series,
    mark_legend_frames,
    merge_crossed_squares,
)
from ..marks.fragments import rebuild_fragmented_circles
from ..marks.image_marks import image_symbols
from ..marks.keyed_marks import add_keyed_marks
from ..marks.stroke_markers import add_stroke_markers, mark_line_rectangles
from ..marks.symbols import find_symbols
from ..marks.text_markers import add_text_markers
from ..model import Box, PartKey, Path, Symbol, Text
from ..normalise.copies import expand_symbols
from ..normalise.occlusion import CoverIndex, cover_rects
from ..page import Page
from ..parts import untiled
from ..read.document import Document
from ..read.interpreter import Interpreter
from ..rules import (
    CIRCLES,
    FILLED_CIRCLES,
    FILLED_SQUARES,
    OPEN_CIRCLES,
    OPEN_SQUARES_OR_CIRCLES,
    PLUSES,
    REBUILT,
    SQUARES,
    SYMBOLS,
    TRIANGLES,
    TURNED,
    FindContext,
    GraphContext,
    Need,
    PageContext,
    Rule,
    Tracer,
    run_rules,
)
from ..spatial import BoxGrid

_TEXT_GREY = 0.1            # grey or black like text: channels within 0.1
_LETTER_MIN_SIZES = 0.67    # letter boxes 0.67 to 2 times the mark's size tall
_LETTER_MAX_SIZES = 2.0     # (the tallest letter box beside a mark)
_LETTER_CELL_PT = 10.0       # letters filed in cells of 10 pt (legends-octave-gnuplot-5e6b71349beb: speed only)
_LETTER_GAP_HEIGHTS = 0.35  # within 0.35 of their height of it


def _letter_like(s: Symbol) -> bool:
    """May a marker be a letter of outlined text: grey or black?"""
    return s.shape not in ("line", "bar", "stem", "tick", "tile") and s.size > 0 and not is_coloured(s.rgb or (0.0, 0.0, 0.0))


def _flanked_by_letters(s: Symbol, boxes: BoxGrid[Box]) -> bool:
    """Is marker s a letter of an unread word: grey or black like text,
    two of the word's letter boxes (`boxes`) of about its size (0.5 to 1.5
    times their height... their height 0.67 to 2 times its size) within
    0.35 of their height of it, on opposite sides of it?  (Not a yellow
    note pointer among a note's letters: ITRS_2011ExecSum-031.)"""
    if not _letter_like(s):
        return False
    near = []
    reach = (0.5 + _LETTER_GAP_HEIGHTS * _LETTER_MAX_SIZES) * s.size
    for b in boxes.near((s.cx, s.cy, s.cx, s.cy), reach):
        h = b[3] - b[1]
        if h < _LETTER_MIN_SIZES * s.size:
            h = max(h, b[2] - b[0])     # (a slanted letter's longer side: "n" on its side)
        if not _LETTER_MIN_SIZES * s.size <= h <= _LETTER_MAX_SIZES * s.size:
            continue
        gx = max(b[0] - s.cx, s.cx - b[2], 0.0) - 0.5 * s.size
        gy = max(b[1] - s.cy, s.cy - b[3], 0.0) - 0.5 * s.size
        if max(gx, gy) <= _LETTER_GAP_HEIGHTS * h:
            near.append(((b[0] + b[2]) / 2 - s.cx, (b[1] + b[3]) / 2 - s.cy))
    return any(u[0] * v[0] + u[1] * v[1] < 0 for i, u in enumerate(near) for v in near[i + 1:])


def find_page_symbols(pdf: Document, it: Interpreter, text_parts: set[PartKey], *, page: Page, tracer: Tracer | None = None) -> list[Symbol]:
    """The marker symbols of the page.  Markers outside the axis ranges are
    kept, even when the plot clips them out of view (the user asked for
    them); each symbol notes the clipping box it was drawn with ('clip'),
    which tells which graph it belongs to.  The steps are the rules of
    FIND_RULES, in order."""
    page.symbol_facts.arrows = []
    ctx = FindContext(page, it, it.paths, text_parts, pdf)
    symbols = run_rules(FIND_RULES, [], ctx, tracer)
    clip_of = {p.idx: p.clip for p in it.paths}
    for f, cs in page.copies.items():      # (a copy's clip: its first's - normalise.copies)
        if f in clip_of:
            for c in cs[1:]:
                clip_of[c] = clip_of[f]
    for s in symbols:
        # (glyph markers carry their own clipping box)
        s.clip = clip_of.get(s.idx, s.clip)
    return symbols


_TOUCHES_SIZES = 0.5  # a symbol touches a box when its centre is within half its size of it


def _drop_rebuilt_outside(symbols: list[Symbol], ctx: FindContext) -> list[Symbol]:
    """Circles rebuilt from curved pieces outside every plot box are the
    round letters of axis labels and titles drawn as outlines, not
    markers: PhysRevResearch.3.033169-009's blue and red tick labels -
    coloured, so the circle rebuilder may use their pieces - and its
    unread epsilon gave circles of the markers' size beside the axes."""
    rects = ctx.page.graph_facts.graph_rects
    return [s for s in symbols if not s.rebuilt or any(
        r[0] - _TOUCHES_SIZES * s.size <= s.cx <= r[2] + _TOUCHES_SIZES * s.size and
        r[1] - _TOUCHES_SIZES * s.size <= s.cy <= r[3] + _TOUCHES_SIZES * s.size for r in rects)]


def _drop_painted_over(symbols: list[Symbol], ctx: FindContext) -> list[Symbol]:
    """Shapes painted over by a later opaque box that hides text (the
    page's hiding paths, occlusion.py) are no points."""
    hidden = ctx.page.text_facts.hiding_paths
    if hidden:
        # (the bars of a plus are strokes by now, and hide nothing: one
        # drawn over another at one place - pdf-stress seed 21's f8b1b270fab6)
        hidden = hidden - {p.idx for p in ctx.paths if p.idx in hidden and p.stroke and not p.fill}
    return [s for s in symbols if s.idx not in hidden]


_COVER_AREAS = 4.0  # a cover hiding a shape is at least 4 times its area
_COVER_WHITE = 0.97  # a cover that erases is white: every channel 0.97 or more


def _drop_covered(symbols: list[Symbol], ctx: FindContext) -> list[Symbol]:
    """Shapes wholly under a later opaque white box at least four times
    their area are erased: no points.  An author
    who moved a legend painted a white box over the old one and drew it
    again elsewhere (boxer 32's Excel chart: the old swatches under a
    white box, read as two square markers that took the chart from its
    bars).  (A shape of about its own size drawn over a mark is the
    mark's face or outline, left to drop_marker_faces; circles rebuilt
    from fragments have no drawing step of their own and stay.)"""
    real = [s for s in symbols if s.idx >= 0 and not s.rebuilt]
    if not real:
        return symbols
    first = min(s.idx for s in real)

    def size(s: Symbol) -> float:
        return s.wide * s.tall
    # (covers too small to hide any symbol left out: ESEUR-161's 52 000
    # square markers, each an opaque box, crowded the index - 12 s)
    least = _COVER_AREAS * max(min(size(s) for s in real), 1e-9)
    # (white boxes only - the page's paper painted back over what is
    # erased: a coloured note box over a plot hides points of its series,
    # which are still data - ITRS_2011ExecSum-031's grey cross under the
    # green "Design H'room" box)
    white = {p.idx for p in ctx.paths if p.fill and (rgb := p.fill_rgb) is not None and
             min(rgb) >= _COVER_WHITE}
    covers = [c for c in cover_rects(ctx.paths, [])
              if c[1] in white and c[1] > first and (c[0][2] - c[0][0]) * (c[0][3] - c[0][1]) >= least]
    if not covers:
        return symbols
    ix = CoverIndex(covers)
    area: dict[int, float] = {}
    for b, i in covers:
        area[i] = max(area.get(i, 0.0), (b[2] - b[0]) * (b[3] - b[1]))
    gone = set()
    for s in real:
        w = s.wide
        h = s.tall
        x0, y0, x1, y1 = s.cx - w / 2, s.cy - h / 2, s.cx + w / 2, s.cy + h / 2
        i0 = s.idx
        hid = set(ix.over(x0, y0, i0))
        if hid:
            hid &= set(ix.over(x1, y1, i0))
        if hid:
            hid &= set(ix.over(x0, y1, i0)) & set(ix.over(x1, y0, i0))
        if any(area[i] >= _COVER_AREAS * max(w * h, 1e-9) for i in hid if i != i0):
            gone.add(id(s))
    return [s for s in symbols if id(s) not in gone] if gone else symbols


def _drop_unread_name_letters(symbols: list[Symbol], ctx: GraphContext) -> list[Symbol]:
    """Round letters of unread outlined names ("o", "e") outside every
    plot: flanked by letters of those names on both sides, close
    (2355585.2355594-006's slanted benchmark names; a legend key has its
    name on one side only, and markers inside a plot may crowd into unread
    "words" of marker shapes)."""
    # (filed by place: pg2c's legends-octave-gnuplot-5e6b71349beb, thousands
    # of bars and of letters, 15 s)
    blobs = ctx.page.text_facts.nominal_blobs
    blob_boxes: BoxGrid[Box] = BoxGrid(_LETTER_CELL_PT)
    for t in blobs:
        blob_boxes.add(t.bbox, t.bbox)
    words = [t for t in ctx.texts if t.outlined and not t.rotated]
    if not blobs and not words:
        return symbols
    graphs = ctx.graphs
    return [s for s in symbols if any(
        g["rect"][0] - _TOUCHES_SIZES * s.size <= s.cx <= g["rect"][2] + _TOUCHES_SIZES * s.size and
        g["rect"][1] - _TOUCHES_SIZES * s.size <= s.cy <= g["rect"][3] + _TOUCHES_SIZES * s.size
        for g in graphs) or not (_flanked_by_letters(s, blob_boxes) or _between_words(s, words))]


_LONE_SIZE_FRAC = 0.25   # a marker inside a plot of one shape: size within 25%
_LONE_GAP_FRAC = 0.3     # a letter beside an unread word: within 0.3 of its height
_FONT_NEAR_PT = 5.0      # text in fonts within 5 pt of a plot (its labels): its letters are no outlines
_TURNED_SLACK_PT = 1.5   # pdf-stress seed 20, 0586ace7de62: a capital up to 1.5 pt taller than the small letter beside it (1.3)
_LONE_MID_FRAC = 0.05    # an axis title letter: within 5% of the plot's middle
_LONE_BEYOND_FRAC = 0.2  # and beyond its edge by 0.2 of the plot's size at most


def _drop_lone_letters(symbols: list[Symbol], ctx: GraphContext) -> list[Symbol]:
    """Letters of outlined text taken for markers outside every plot, on a
    page whose graphs' text is all drawn as outlines (none in fonts within
    5 pt of a plot: Gold_1-s2.0-S016764232400131X-main-031): grey or black like text, with no
    marker of their shape, colour and size (within 25%) inside any plot,
    and either right beside an unread outlined word on its line (within 0.3
    of its height: a legend key stands 0.8 of a font size or more from its
    name) or alone at the middle of a plot's side, beyond it, where an axis
    title stands.  (Ghostscript -dNoOutputFonts copies of the user's test
    PDFs: the "x" of the axis title and of the legend name "step-x" each
    came out as a point.)"""
    # (graphs with no text in fonts near them: elsewhere a legend's grey
    # key beside an unread word is a key - 1356058.1356080-007's Figure 6;
    # a page's caption and references in fonts do not count -
    # Gold_1-s2.0-S016764232400131X-main-031's "o" of the outlined
    # "FN of HS-method" beside its plot)
    graphs = ctx.graphs
    if not graphs:
        return symbols
    near = _FONT_NEAR_PT

    def box(t: Text) -> Box:
        (ax, ay), (bx, by), (ux, uy) = t.p0, t.p1, t.up or (0.0, 0.0)
        xs, ys = (ax, bx, ax + ux, bx + ux), (ay, by, ay + uy, by + uy)
        return min(xs), min(ys), max(xs), max(ys)
    # (text of unknown characters is no better than outlines: pdftocairo's
    # U+FFFD for each glyph, the "H" of "Hen" a point - pdf-stress seed 20's
    # 0586ace7de62)
    if any(t.text.replace("\ufffd", "").strip() and any(g["rect"][0] - near <= b[2] and b[0] <= g["rect"][2] + near and
                                      g["rect"][1] - near <= b[3] and b[1] <= g["rect"][3] + near for g in graphs)
           for t in ctx.it.texts for b in (box(t),)):
        return symbols
    blob_boxes = [t.bbox for t in ctx.page.text_facts.nominal_blobs]
    blob_boxes += [t.bbox for t in ctx.texts if t.outlined]
    if not blob_boxes:
        return symbols

    def inside(s: Symbol) -> bool:
        m = _TOUCHES_SIZES * s.size
        return any(inside_rect(g['rect'], s.cx, s.cy, m)
                   for g in graphs)

    def texty(s: Symbol) -> bool:
        rgb = s.rgb or (0.0, 0.0, 0.0)
        return not is_coloured(rgb) and s.size > 0 and \
            s.shape not in ("line", "bar", "stem", "tick", "tile", "area")

    def beside_word(s: Symbol) -> bool:
        x0, x1 = s.cx - s.size / 2, s.cx + s.size / 2
        for b in blob_boxes:
            h = b[3] - b[1]
            if h <= 0 or not b[1] <= s.cy <= b[3] or s.size > h + 0.5:
                continue
            # (touching it, or just into it: Gold_1-s2.0-S016764232400131X-
            # main page 31's "o" of "of", 0.6 pt into the "f" beside it)
            if abs(x0 - b[2]) <= _LONE_GAP_FRAC * h or abs(b[0] - x1) <= _LONE_GAP_FRAC * h:
                return True
        # (or below or above a turned word, taller than wide or a letter
        # with the next one beyond it: the "H" of "Hen" beside a y axis -
        # pdf-stress seed 20's 0586ace7de62)
        def turned(b: Box, up: bool) -> bool:
            w = b[2] - b[0]
            return b[3] - b[1] > w or any(
                c[0] < b[2] and b[0] < c[2] and c is not b and
                abs(c[1] - b[3] if up else b[1] - c[3]) <= _LONE_GAP_FRAC * w for c in blob_boxes)
        y0, y1 = s.cy - s.size / 2, s.cy + s.size / 2
        for b in blob_boxes:
            w = b[2] - b[0]
            if w <= 0 or not b[0] <= s.cx <= b[2] or s.size > w + _TURNED_SLACK_PT:
                continue
            if any(abs(gap) <= _LONE_GAP_FRAC * w and turned(b, up) for gap, up in ((b[1] - y1, True), (y0 - b[3], False))):
                return True
        return False

    def axis_title(s: Symbol) -> bool:
        for g in graphs:
            x0, y0, x1, y1 = g["rect"]
            w, h = x1 - x0, y1 - y0
            if abs(s.cx - (x0 + x1) / 2) <= _LONE_MID_FRAC * w and (
                    0 < y0 - s.cy <= _LONE_BEYOND_FRAC * h or 0 < s.cy - y1 <= _LONE_BEYOND_FRAC * h):
                return True
            if abs(s.cy - (y0 + y1) / 2) <= _LONE_MID_FRAC * h and (
                    0 < x0 - s.cx <= _LONE_BEYOND_FRAC * w or 0 < s.cx - x1 <= _LONE_BEYOND_FRAC * w):
                return True
        return False
    cands = [k for k, s in enumerate(symbols) if texty(s) and not inside(s)]
    if not cands:
        return symbols
    kinds = [(s.shape, s.rgb or (0.0, 0.0, 0.0), s.size) for s in symbols if inside(s)]

    def has_twin(s: Symbol) -> bool:
        rgb = s.rgb or (0.0, 0.0, 0.0)
        return any(sh == s.shape and max(abs(a - b) for a, b in zip(c, rgb)) <= _TEXT_GREY and
                   abs(sz - s.size) <= _LONE_SIZE_FRAC * max(sz, s.size) for sh, c, sz in kinds)
    drop = {k for k in cands if not has_twin(symbols[k]) and
            (beside_word(symbols[k]) or axis_title(symbols[k]))}
    return [s for k, s in enumerate(symbols) if k not in drop] if drop else symbols


_WORD_SPACE_SIZES = 0.5   # a word on each side within half its font size


def _between_words(s: Symbol, words: list[Text]) -> bool:
    """Is marker s a one-letter word of a line of outlined text: grey or
    black like text, no taller than the words, with a read outlined word
    on its baseline on each side within half their font size?  (The "x"
    of matplotlib's outlined title "GraphGeometry 1: linear 0..1 x 0..1" in the
    user's matplotlib-svg-libreoffice-sigdigits, 0.4 of the font size from
    each "0..1"; a legend key is 0.8 of a font size or more from its
    name.)"""
    if not _letter_like(s):
        return False
    x0, x1 = s.cx - s.size / 2, s.cx + s.size / 2
    left = right = False
    for t in words:
        b = t.bbox
        fs = t.size
        if fs <= 0 or s.size > b[3] - b[1] + 0.5 or not b[1] - 0.5 <= s.cy - s.size / 2 <= b[3]:
            continue
        if 0 <= x0 - b[2] <= _WORD_SPACE_SIZES * fs:
            left = True
        elif 0 <= b[0] - x1 <= _WORD_SPACE_SIZES * fs:
            right = True
    return left and right


_HATCH_MIN = 20         # a hatch: twenty shapes or more in one clip
_HATCH_SIZE_FRAC = 0.05  # of one size within 5%
_HATCH_CELL_PT = 20.0   # (the rectangles filed in cells of 20 pt)
_HATCH_BOX_PT = 0.5     # clipped to a drawn rectangle's box within 0.5 pt
_HATCH_DOT_MAX_PT = 3.0  # each 3 pt across or less
_HATCH_EVEN = 0.1       # tiled: their rows and columns evenly spaced within 10%
_HATCH_PLACE_PT = 0.5     # one place within 0.5 pt (tiles round alike)
_HATCH_PER_ROW = 1.5    # one and a half times as many as its rows or columns (pdf-stress seed 20, 5dbb038d21d9: 1.0)
_HATCH_PLOT_WIDE = 0.95  # a clip box 95% as wide as its plot is the plot's (a broken axis's half), no bar
_HATCH_LOOSE_MAX = 2000  # unclipped dots looked at on pages of 2000 symbols or fewer


def _drop_hatch_dots(symbols: list[Symbol], ctx: GraphContext) -> list[Symbol]:
    """Shapes tiled inside a bar as its hatch pattern are no points: twenty
    or more of one shape, size (within 5%, 3 pt or less) and colour, each clipped to a
    box (or, on a page of no clipped symbols and 2000 symbols at most,
    lying wholly) within a filled or outlined rectangle drawn on the page (within 0.5 pt) that
    lies inside a plot and is not the plot's box - data markers are clipped
    to the plot - and tiled, their rows and columns evenly spaced.  matplotlib's pgf backend draws a hatch so, its dots ".."
    as small circles tiled by cm, each tile clipped to the bar (the user's
    matplotlib-pgfpdflatex-styles page 32: 815 dots took the bar chart for
    a scatter)."""
    # (the distinct clip boxes inside a plot that are not its box - data
    # markers are clipped to the plot: ESEUR-161's 52 000 squares took
    # minutes against every rectangle)
    def inner(c: Box) -> bool:
        # (or wholly outside every plot: the swatches of a legend beside
        # the plot hold the hatch too - matplotlib-pgf-pdflatex-styles page
        # 26, whose legend's dotted swatch gave five points)
        # (a box as wide as the plot (95%) is a part of the plot, no bar:
        # 3626717-019's two halves of a broken axis, one graph)
        return any(g["rect"][0] - 1 <= c[0] and c[2] <= g["rect"][2] + 1 and g["rect"][1] - 1 <= c[1] and
                   c[3] <= g["rect"][3] + 1 and max(abs(a - b) for a, b in zip(c, g["rect"])) > 1 and
                   c[2] - c[0] < _HATCH_PLOT_WIDE * (g["rect"][2] - g["rect"][0])
                   for g in ctx.graphs) or \
            (bool(ctx.graphs) and all(c[0] >= g["rect"][2] or c[2] <= g["rect"][0] or
                                      c[1] >= g["rect"][3] or c[3] <= g["rect"][1] for g in ctx.graphs))
    clips: dict[tuple, bool] = {}
    for s in symbols:
        c = s.clip
        if c and c not in clips:
            clips[c] = inner(c)
    # (dots with no clip of their own, wholly inside their bar: pdftocairo
    # drops a clip that cuts nothing - the user's pdftocairo-outlines
    # thr-stages.symbols._HATCH_MIN; looked at on small pages only)
    loose = not any(clips.values()) and len(symbols) <= _HATCH_LOOSE_MAX
    if not any(clips.values()) and not loose:
        return symbols
    rects = []
    owner: dict[Box, Path] = {}
    for p in ctx.paths:
        # (a bar drawn as an outline holds a hatch too: matplotlib's
        # fill=False hatched bars, make-test-pdfs.sh's
        # thr-stages.symbols._HATCH_MIN)
        if not p.fill and not p.stroke:
            continue
        for sp in p.subpaths:
            if len(sp.segs) in (3, 4) and not sp.segs.has_curves() and (p.fill or sp.closed):
                q = vertices(sp)
                r = (min(v[0] for v in q), min(v[1] for v in q), max(v[0] for v in q), max(v[1] for v in q))
                if inner(r):
                    rects.append(r)
                    owner[r] = p
    if not rects:
        return symbols
    t = _HATCH_BOX_PT
    # (the smallest rectangle holding the clip: its bar, not the plot's
    # background a little inside the plot box)
    places = list(dict.fromkeys(rects))
    grid: BoxGrid[int] = BoxGrid(_HATCH_CELL_PT)
    for n, r in enumerate(places):
        grid.add(n, r)

    def smallest(b: Box) -> Box | None:
        holds = [n for n in grid.near((b[0], b[1], b[0], b[1]), t) if (r := places[n])[0] - t <= b[0] and b[2] <= r[2] + t and
                 r[1] - t <= b[1] and b[3] <= r[3] + t]
        if not holds:
            return None
        return places[min(holds, key=lambda n: ((places[n][2] - places[n][0]) * (places[n][3] - places[n][1]), n))]
    bar_of = {c: smallest(c) for c, ok in clips.items() if ok}
    groups: dict[tuple, list[int]] = {}
    bar_key: dict[int, Box] = {}

    def holder(s: Symbol) -> Box | None:
        r0 = s.size / 2
        return smallest((s.cx - r0, s.cy - r0, s.cx + r0, s.cy + r0))
    for k, s in enumerate(symbols):
        clip = s.clip
        # (small marks only: the segments and swatches of a bar chart are
        # clipped to boxes inside a plot too - 2609.01527v1-004)
        if s.size > _HATCH_DOT_MAX_PT or s.shape in ("bar", "line", "stem", "tick", "tile", "rectangle"):
            continue
        bar = bar_of.get(clip) if clip else None
        if bar is None and loose:
            bar = holder(s)
        if bar is not None:
            groups.setdefault((bar, s.shape, s.rgb), []).append(k)
            bar_key[id(s)] = bar
    def tiled(ks: list[int]) -> bool:
        # (columns and rows holding several each, or one row or two: 32
        # markers in a shaded stretch of a plot, each at an x of its own a
        # half point from the next, are no hatch - pdf-stress seed 20's
        # 5dbb038d21d9)
        cols, rows = (len(distinct_places([getattr(symbols[k], c) for k in ks], _HATCH_PLACE_PT)) for c in ("cx", "cy"))
        return min(cols, rows) <= 2 or len(ks) >= _HATCH_PER_ROW * max(cols, rows)

    def lattice(vals: list[float]) -> bool:
        # (evenly spaced: a hatch is tiled; data markers in rows have
        # values of their own along them - 2609.01527v1-004's IPC diamonds)
        u = distinct_places(vals, _HATCH_PLACE_PT)
        if len(u) < 3:
            return len(u) >= 1
        d = steps_between(u)
        # (a tile missing here and there leaves a gap of two or three
        # steps: matplotlib-pgf-pdflatex-styles page 26, whose dot tiles
        # run past their bars, clipped, some taken out by drop_covered)
        step = min(d)
        return all(abs(g - round(g / step) * step) <= _HATCH_EVEN * step + 0.2 for g in d)
    drop: set[int] = set()
    for ks in groups.values():
        sizes = [symbols[k].size for k in ks]
        if len(ks) >= _HATCH_MIN and max(sizes) <= (1 + _HATCH_SIZE_FRAC) * min(sizes) and \
                lattice([symbols[k].cx for k in ks]) and lattice([symbols[k].cy for k in ks]) and tiled(ks):
            drop.update(ks)
            # (the rectangle is a bar, outlined though it be alone)
            owner[bar_key[id(symbols[ks[0]])]].hatched = True
    return [s for k, s in enumerate(symbols) if k not in drop] if drop else symbols


# The marker symbols of a page (find_page_symbols), before the graphs are
# described: the shapes that may be markers; markers broken into pieces
# put back together (before the filters below, which would take the
# pieces for specks); then shapes that are painted over, highlight boxes
# and rings round a marker, specks, stray bits and arrowheads, none of
# them a point of its own; and markers drawn as small pictures.
# What rules need (rules.Need) besides the symbols' shapes (rules.py): each
# a condition without which its rule changes nothing.
HIDING_PATHS: Need[PageContext] = Need("paths hidden under others",
                                        lambda ss, c: bool(c.page.text_facts.hiding_paths))
IMAGE_MARKS: Need[FindContext] = Need("pictures used as markers", lambda ss, c: bool(c.it.image_marks))
TEXTS: Need[GraphContext] = Need("words", lambda ss, c: bool(c.texts))
NOTE_BOXES: Need[GraphContext] = Need("framed boxes", lambda ss, c: bool(c.boxes))
# (_drop_unread_name_letters and _drop_lone_letters: the boxes of names read
# as blobs, or words drawn as outlines)
LETTER_BOXES: Need[GraphContext] = Need(
    "names unread or drawn as outlines",
    lambda ss, c: bool(c.page.text_facts.nominal_blobs) or any(t.outlined for t in c.texts))
# (fill_circles_under_dots: a filled circle set as text, standing upright)
DOT_GLYPHS: Need[GraphContext] = Need(
    "dots set as text", lambda ss, c: any(t.up and t.text.strip() == "\u25cf" for t in c.it.texts))


FIND_RULES: list[Rule[FindContext]] = [
    Rule("find_symbols", lambda s, c: find_symbols(untiled(c.paths, c.page), c.it.glyph_symbols, c.text_parts,
                                                   c.page.text_facts.blob_parts),
         "the shapes that may be markers (not heat map tiles): vector shapes, crossing strokes, Dingbats glyphs"),
    Rule("copy_markers", lambda s, c: expand_symbols(s, c.page.copies), expand_symbols.__doc__),
    Rule("drop_canvas_ends", lambda s, c: drop_canvas_ends(s, c.paths, c.page.media), drop_canvas_ends.__doc__,
         needs=(SYMBOLS,)),
    Rule("drop_lone_turned", lambda s, c: drop_lone_turned(s), drop_lone_turned.__doc__, needs=(TURNED,)),
    Rule("rebuild_fragmented_circles",
         lambda s, c: rebuild_fragmented_circles(c.paths, s, c.text_parts, c.pdf.warnings, c.page.number),
         rebuild_fragmented_circles.__doc__),
    Rule("drop_rebuilt_outside", _drop_rebuilt_outside, needs=(REBUILT,)),
    Rule("drop_painted_over", _drop_painted_over, needs=(SYMBOLS, HIDING_PATHS)),
    Rule("drop_covered", _drop_covered, needs=(SYMBOLS,)),
    Rule("drop_highlight_boxes", lambda s, c: drop_highlight_boxes(s), drop_highlight_boxes.__doc__,
         needs=(OPEN_SQUARES_OR_CIRCLES,)),
    Rule("drop_marker_faces", lambda s, c: drop_marker_faces(s, c.paths), drop_marker_faces.__doc__, needs=(CIRCLES,)),
    Rule("drop_marker_halos", lambda s, c: drop_marker_halos(s), drop_marker_halos.__doc__, needs=(SYMBOLS,)),
    Rule("drop_outline_rings", lambda s, c: drop_outline_rings(s), drop_outline_rings.__doc__, needs=(SYMBOLS,)),
    Rule("drop_outlines_of_fills", lambda s, c: drop_outlines_of_fills(s), drop_outlines_of_fills.__doc__,
         needs=(SYMBOLS,)),
    Rule("drop_dotted_outlines", lambda s, c: drop_dotted_outlines(s, c.paths), drop_dotted_outlines.__doc__,
         needs=(SQUARES,)),
    Rule("drop_hidden_dots", lambda s, c: drop_hidden_dots(s, c.paths), drop_hidden_dots.__doc__, needs=(FILLED_CIRCLES,)),
    Rule("drop_covered_bits", lambda s, c: drop_covered_bits(s, c.paths), drop_covered_bits.__doc__, needs=(SYMBOLS,)),
    Rule("drop_specks", lambda s, c: drop_specks(s), drop_specks.__doc__, needs=(SYMBOLS,)),
    Rule("drop_arrowheads", lambda s, c: drop_arrowheads(s, c.paths, c.page.symbol_facts.arrows), drop_arrowheads.__doc__,
         needs=(TRIANGLES,)),
    Rule("add_image_symbols", lambda s, c: s + image_symbols(c.it.image_marks, c.paths),
         "markers drawn as small pictures (shadows dropped)", needs=(IMAGE_MARKS,)),
]

# The shapes that only look like markers once the graphs are known
# (filters/placed.py), run on the page's symbols after FIND_RULES.

def _text_markers(s: list[Symbol], c: GraphContext) -> list[Symbol]:
    """add_text_markers, the letters it made markers taken out of the
    page's texts (in place): no data labels, legend names or titles."""
    used: set[int] = set()
    out = add_text_markers(s, c.paths, c.graphs, c.texts, used)
    if used:
        c.texts[:] = [t for t in c.texts if id(t) not in used]
    return out

GRAPH_RULES: list[Rule[GraphContext]] = [
    Rule("drop_plot_backgrounds", lambda s, c: drop_plot_backgrounds(s, c.graphs), drop_plot_backgrounds.__doc__,
         needs=(FILLED_SQUARES,)),
    Rule("drop_broken_copies", lambda s, c: drop_broken_copies(s, c.graphs), drop_broken_copies.__doc__, needs=(SYMBOLS,)),
    Rule("drop_key_backgrounds", lambda s, c: drop_key_backgrounds(s, c.texts), drop_key_backgrounds.__doc__, needs=(SYMBOLS,)),
    Rule("drop_unread_name_letters", _drop_unread_name_letters, needs=(SYMBOLS, LETTER_BOXES)),
    Rule("drop_lone_letters", _drop_lone_letters, needs=(SYMBOLS, LETTER_BOXES)),
    Rule("drop_corner_ticks", lambda s, c: drop_corner_ticks(s, c.graphs), drop_corner_ticks.__doc__, needs=(PLUSES,)),
    Rule("drop_grid_crossings", lambda s, c: drop_grid_crossings(s, c.graphs), drop_grid_crossings.__doc__, needs=(PLUSES,)),
    Rule("drop_symbols_in_prose", lambda s, c: drop_symbols_in_prose(s, c.texts, c.graphs),
         drop_symbols_in_prose.__doc__, needs=(SYMBOLS, TEXTS)),
    Rule("drop_box_dashes", lambda s, c: drop_box_dashes(s, c.texts, c.boxes, c.graphs), drop_box_dashes.__doc__,
         needs=(SYMBOLS, NOTE_BOXES, TEXTS)),
    Rule("drop_rule_joints", lambda s, c: drop_rule_joints(s, c.paths), drop_rule_joints.__doc__, needs=(SQUARES,)),
    Rule("drop_pattern_dashes", lambda s, c: drop_pattern_dashes(s, c.paths, page=c.page), drop_pattern_dashes.__doc__,
         needs=(SYMBOLS,)),
    Rule("drop_hatch_dots", _drop_hatch_dots, needs=(SYMBOLS,)),
    Rule("add_dash_markers", lambda s, c: add_dash_markers(s, c.paths, c.graphs, page=c.page), add_dash_markers.__doc__),
    Rule("drop_side_ticks", lambda s, c: drop_side_ticks(s, c.graphs), drop_side_ticks.__doc__, needs=(FILLED_SQUARES,)),
    Rule("mark_big_series", lambda s, c: mark_big_series(s, c.texts, c.graphs, c.paths), mark_big_series.__doc__, needs=(SYMBOLS,)),
    Rule("add_stroke_markers", lambda s, c: add_stroke_markers(s, c.paths, c.graphs, page=c.page), add_stroke_markers.__doc__),
    Rule("add_keyed_marks", lambda s, c: add_keyed_marks(s, c.paths, c.graphs, c.texts), add_keyed_marks.__doc__),
    Rule("mark_line_rectangles", lambda s, c: mark_line_rectangles(s, c.paths, c.graphs), mark_line_rectangles.__doc__),
    Rule("add_text_markers", lambda s, c: _text_markers(s, c), add_text_markers.__doc__),
    Rule("drop_foreign_crowds", lambda s, c: drop_foreign_crowds(s, c.graphs, page=c.page), drop_foreign_crowds.__doc__,
         needs=(SYMBOLS,)),
    Rule("mark_legend_frames", lambda s, c: mark_legend_frames(s, c.paths, c.graphs, page=c.page), mark_legend_frames.__doc__,
         needs=(SYMBOLS,)),
    Rule("fill_circles_under_dots", lambda s, c: fill_circles_under_dots(s, c.it.texts),
         fill_circles_under_dots.__doc__, needs=(OPEN_CIRCLES, DOT_GLYPHS)),
    Rule("merge_crossed_squares", lambda s, c: merge_crossed_squares(s), merge_crossed_squares.__doc__, needs=(PLUSES,)),
    Rule("drop_diagram_icons", lambda s, c: drop_diagram_icons(s, c.paths, c.texts, c.graphs), drop_diagram_icons.__doc__,
         needs=(SYMBOLS,)),
    Rule("drop_far_symbols", lambda s, c: drop_far_symbols(
        s, c.graphs, [*c.texts, *c.page.text_facts.nominal_blobs]), drop_far_symbols.__doc__, needs=(SYMBOLS,)),
    Rule("drop_caption_marks", lambda s, c: drop_caption_marks(s, c.graphs, c.texts), drop_caption_marks.__doc__,
         needs=(SYMBOLS,)),
    Rule("drop_sample_dashes", lambda s, c: drop_sample_dashes(s, c.paths), drop_sample_dashes.__doc__,
         needs=(SYMBOLS,)),
]
