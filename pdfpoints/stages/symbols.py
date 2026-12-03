"""Finding a page's marker symbols: FIND_RULES before the graphs are
described, GRAPH_RULES once they are known.
"""

from __future__ import annotations


from ..read.document import Document
from ..marks.fragments import rebuild_fragmented_circles
from ..marks.image_marks import image_symbols
from ..read.interpreter import Interpreter
from ..model import Box, Point, Symbol
from ..page import Page
from ..parts import untiled
from ..rules import Context, Rule, Tracer, run_rules
from ..marks.filters import (
    add_dash_markers,
    drop_arrowheads,
    drop_box_dashes,
    drop_corner_ticks,
    drop_diagram_icons,
    drop_covered_bits,
    drop_foreign_crowds,
    drop_hidden_dots,
    drop_highlight_boxes,
    drop_lone_turned,
    drop_marker_faces,
    drop_outline_rings,
    drop_pattern_dashes,
    drop_plot_backgrounds,
    drop_rule_joints,
    drop_specks,
    drop_symbols_in_prose,
    fill_circles_under_dots,
    mark_legend_frames,
    merge_crossed_squares)
from ..marks.symbols import find_symbols
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    pass




_TEXT_GREY = 0.1            # grey or black like text: channels within 0.1
_LETTER_MIN_SIZES = 0.67    # letter boxes 0.67 to 2 times the mark's size tall
_LETTER_MAX_SIZES = 2.0     # (the tallest letter box beside a mark)
_LETTER_GAP_HEIGHTS = 0.35  # within 0.35 of their height of it


def _flanked_by_letters(s: Symbol, boxes: list[Box]) -> bool:
    """Is marker s a letter of an unread word: grey or black like text,
    two of the word's letter boxes (`boxes`) of about its size (0.5 to 1.5
    times their height... their height 0.67 to 2 times its size) within
    0.35 of their height of it, on opposite sides of it?  (Not a yellow
    note pointer among a note's letters: ITRS_2011ExecSum-031.)"""
    if s["shape"] in ("line", "bar", "stem", "tick", "tile") or s["size"] <= 0:
        return False
    rgb = s.get("rgb") or (0.0, 0.0, 0.0)
    if max(rgb) - min(rgb) > _TEXT_GREY:
        return False
    near = []
    for b in boxes:
        h = b[3] - b[1]
        if not _LETTER_MIN_SIZES * s["size"] <= h <= _LETTER_MAX_SIZES * s["size"]:
            continue
        gx = max(b[0] - s["cx"], s["cx"] - b[2], 0.0) - 0.5 * s["size"]
        gy = max(b[1] - s["cy"], s["cy"] - b[3], 0.0) - 0.5 * s["size"]
        if max(gx, gy) <= _LETTER_GAP_HEIGHTS * h:
            near.append(((b[0] + b[2]) / 2 - s["cx"], (b[1] + b[3]) / 2 - s["cy"]))
    return any(u[0] * v[0] + u[1] * v[1] < 0 for i, u in enumerate(near) for v in near[i + 1:])


def find_page_symbols(pdf: Document, it: Interpreter, text_parts: set[Point], *, page: Page, tracer: Tracer | None = None) -> list[Symbol]:
    """The marker symbols of the page.  Markers outside the axis ranges are
    kept, even when the plot clips them out of view (the user asked for
    them); each symbol notes the clipping box it was drawn with ('clip'),
    which tells which graph it belongs to.  The steps are the rules of
    FIND_RULES, in order."""
    page.arrows = []
    ctx = Context(page=page, it=it, paths=it.paths, text_parts=text_parts, pdf=pdf)
    symbols = run_rules(FIND_RULES, [], ctx, tracer)
    clip_of = {p["idx"]: p.get("clip") for p in it.paths}
    for s in symbols:
        # (glyph markers carry their own clipping box)
        s["clip"] = clip_of[s["idx"]] if s["idx"] in clip_of else s.get("clip")
    return symbols


_TOUCHES_SIZES = 0.5  # a symbol touches a box when its centre is within half its size of it


def _drop_rebuilt_outside(symbols: list[Symbol], ctx: Context) -> list[Symbol]:
    """Circles rebuilt from curved pieces outside every plot box are the
    round letters of axis labels and titles drawn as outlines, not
    markers: PhysRevResearch.3.033169-009's blue and red tick labels -
    coloured, so the circle rebuilder may use their pieces - and its
    unread epsilon gave circles of the markers' size beside the axes."""
    rects = ctx.page.graph_rects
    return [s for s in symbols if not s.get("rebuilt") or any(
        r[0] - _TOUCHES_SIZES * s["size"] <= s["cx"] <= r[2] + _TOUCHES_SIZES * s["size"] and
        r[1] - _TOUCHES_SIZES * s["size"] <= s["cy"] <= r[3] + _TOUCHES_SIZES * s["size"] for r in rects)]


def _drop_painted_over(symbols: list[Symbol], ctx: Context) -> list[Symbol]:
    """Shapes painted over by a later opaque box that hides text (the
    page's hiding paths, occlusion.py) are no points."""
    hidden = ctx.page.hiding_paths
    return [s for s in symbols if s["idx"] not in hidden]


def _drop_unread_name_letters(symbols: list[Symbol], ctx: Context) -> list[Symbol]:
    """Round letters of unread outlined names ("o", "e") outside every
    plot: flanked by letters of those names on both sides, close
    (2355585.2355594-006's slanted benchmark names; a legend key has its
    name on one side only, and markers inside a plot may crowd into unread
    "words" of marker shapes)."""
    blob_boxes = [t["bbox"] for t in ctx.page.nominal_labels if t.get("text") is None]
    if not blob_boxes:
        return symbols
    graphs = ctx.graphs
    return [s for s in symbols if any(
        g["rect"][0] - _TOUCHES_SIZES * s["size"] <= s["cx"] <= g["rect"][2] + _TOUCHES_SIZES * s["size"] and
        g["rect"][1] - _TOUCHES_SIZES * s["size"] <= s["cy"] <= g["rect"][3] + _TOUCHES_SIZES * s["size"]
        for g in graphs) or not _flanked_by_letters(s, blob_boxes)]


# The marker symbols of a page (find_page_symbols), before the graphs are
# described: the shapes that may be markers; markers broken into pieces
# put back together (before the filters below, which would take the
# pieces for specks); then shapes that are painted over, highlight boxes
# and rings round a marker, specks, stray bits and arrowheads, none of
# them a point of its own; and markers drawn as small pictures.
FIND_RULES = [
    Rule("find_symbols", lambda s, c: find_symbols(untiled(c.paths, c.page), c.it.glyph_symbols, c.text_parts,
                                                   c.page.blob_parts),
         "the shapes that may be markers (not heat map tiles): vector shapes, crossing strokes, Dingbats glyphs"),
    Rule("drop_lone_turned", lambda s, c: drop_lone_turned(s), drop_lone_turned.__doc__),
    Rule("rebuild_fragmented_circles",
         lambda s, c: rebuild_fragmented_circles(c.paths, s, c.text_parts, c.pdf.warnings, c.page.number),
         rebuild_fragmented_circles.__doc__),
    Rule("drop_rebuilt_outside", _drop_rebuilt_outside),
    Rule("drop_painted_over", _drop_painted_over),
    Rule("drop_highlight_boxes", lambda s, c: drop_highlight_boxes(s), drop_highlight_boxes.__doc__),
    Rule("drop_marker_faces", lambda s, c: drop_marker_faces(s, c.paths), drop_marker_faces.__doc__),
    Rule("drop_outline_rings", lambda s, c: drop_outline_rings(s), drop_outline_rings.__doc__),
    Rule("drop_hidden_dots", lambda s, c: drop_hidden_dots(s, c.paths), drop_hidden_dots.__doc__),
    Rule("drop_covered_bits", lambda s, c: drop_covered_bits(s, c.paths), drop_covered_bits.__doc__),
    Rule("drop_specks", lambda s, c: drop_specks(s), drop_specks.__doc__),
    Rule("drop_arrowheads", lambda s, c: drop_arrowheads(s, c.paths, c.page.arrows), drop_arrowheads.__doc__),
    Rule("add_image_symbols", lambda s, c: s + image_symbols(c.it.image_marks, c.paths),
         "markers drawn as small pictures (shadows dropped)"),
]

# The shapes that only look like markers once the graphs are known
# (filters/placed.py), run on the page's symbols after FIND_RULES.
GRAPH_RULES = [
    Rule("drop_plot_backgrounds", lambda s, c: drop_plot_backgrounds(s, c.graphs), drop_plot_backgrounds.__doc__),
    Rule("drop_unread_name_letters", _drop_unread_name_letters),
    Rule("drop_corner_ticks", lambda s, c: drop_corner_ticks(s, c.graphs), drop_corner_ticks.__doc__),
    Rule("drop_symbols_in_prose", lambda s, c: drop_symbols_in_prose(s, c.texts, c.graphs),
         drop_symbols_in_prose.__doc__),
    Rule("drop_box_dashes", lambda s, c: drop_box_dashes(s, c.texts, c.boxes, c.graphs), drop_box_dashes.__doc__),
    Rule("drop_rule_joints", lambda s, c: drop_rule_joints(s, c.paths), drop_rule_joints.__doc__),
    Rule("drop_pattern_dashes", lambda s, c: drop_pattern_dashes(s, c.paths), drop_pattern_dashes.__doc__),
    Rule("add_dash_markers", lambda s, c: add_dash_markers(s, c.paths, c.graphs), add_dash_markers.__doc__),
    Rule("drop_foreign_crowds", lambda s, c: drop_foreign_crowds(s, c.graphs), drop_foreign_crowds.__doc__),
    Rule("mark_legend_frames", lambda s, c: mark_legend_frames(s, c.paths, c.graphs), mark_legend_frames.__doc__),
    Rule("fill_circles_under_dots", lambda s, c: fill_circles_under_dots(s, c.it.texts),
         fill_circles_under_dots.__doc__),
    Rule("merge_crossed_squares", lambda s, c: merge_crossed_squares(s), merge_crossed_squares.__doc__),
    Rule("drop_diagram_icons", lambda s, c: drop_diagram_icons(s, c.paths, c.texts, c.graphs), drop_diagram_icons.__doc__),
]
