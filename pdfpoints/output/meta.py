"""Records of the -meta file: one per graph."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Literal, NamedTuple, TypedDict

from ..graphs.lookup import facet_grid
from ..model import Axis, GraphOut, resolve_named_tuple
from ..scales import map_number

if TYPE_CHECKING:
    from .row_record import Row


class TickEnds(NamedTuple):
    """An axis's lowest and highest labelled ticks: numbers on a scale,
    names on a category axis, neither if unknown."""
    numbers: tuple[float, float] | None = None
    names: tuple[str, str] | None = None


resolve_named_tuple(TickEnds)


class MetaRecord(TypedDict):
    """One graph's row of the --meta file (graph_meta; meta_cells writes
    it as the file's cells)."""
    page: int
    graph: int | None         # (None: a graph left unnumbered)
    title: str
    figure: str
    caption: str
    tool: str
    tool_guess: str
    points: int
    x_ticks: TickEnds
    y_ticks: TickEnds
    axis2: str
    axis2_ticks: TickEnds
    value_name: str


def meta_cells(m: MetaRecord) -> dict[str, object]:
    """A record as the --meta file's cells: each axis's ends as its
    _tick_min and _tick_max columns, "" where unknown."""
    out: dict[str, object] = {k: v for k, v in m.items() if not k.endswith("_ticks")}
    out["graph"] = "" if m["graph"] is None else m["graph"]
    for axis, ends in (("x", m["x_ticks"]), ("y", m["y_ticks"]), ("axis2", m["axis2_ticks"])):
        out[f"{axis}_tick_min"], out[f"{axis}_tick_max"] = ends.numbers or ends.names or ("", "")
    return out


class RunInfo:
    """What a run tells its caller beside the rows (pipeline.extract):
    the number of graphs found, the pages with graphs, the reader's
    warnings, the pages skipped when memory ran out, the --meta records,
    the --namecol axis names and the PDFPOINTS_WHY lines.  Graphs are
    numbered on each page from 1, so no count runs through the document."""
    __slots__ = (
        "axis_names",
        "graph_pages",
        "graphs",
        "habit_graphs",
        "habits",
        "json",
        "json_graphs",
        "json_internal",
        "meta",
        "misread_pages",
        "out_of_memory",
        "page_rules",
        "page_why",
        "pages_read",
        "panel_names",
        "part_names",
        "twin_names",
        "warnings",
        "why",
    )

    def __init__(self) -> None:
        self.graphs = 0
        self.graph_pages: list[int] = []
        self.misread_pages: list[int] = []  # an axis there has numbers that all read alike (graphs.unread.misread_scales)
        self.warnings: list[str] = []
        self.out_of_memory: list[int] = []
        self.meta: list[MetaRecord] = []
        self.axis_names: dict[tuple[int, int], tuple[str, str]] = {}
        # the top x axis's and right y axis's descriptions, "" where none:
        # the names of their columns (cli.column_heads)
        self.twin_names: dict[tuple[int, int], tuple[str, str, str]] = {}
        # the x and y descriptions of a lattice's panels, by page, graph and
        # plot (row_record.panel_key), where they are not all the same
        self.panel_names: dict[tuple[int, int, tuple[float, ...]], tuple[str, str]] = {}
        # the headings of a legend's two parts: the names of their columns
        self.part_names: dict[tuple[int, int], tuple[str, str]] = {}
        self.why: list[str] = []
        # --json: each graph's record (output/jsonout.graph_records), the
        # pages read, and each page's PDFPOINTS_WHY lines
        self.json = False
        self.json_internal = False      # (with --internal: the [internal] fields too)
        self.json_graphs: list[dict[str, Any]] = []
        self.pages_read: list[int] = []
        self.page_why: dict[int, list[str]] = {}
        # --habits: the habit record is written as well (cli._write_habits);
        # the rules and normalisers that changed something, page by page
        self.habits = False
        self.page_rules: dict[int, list[tuple[str, int, int, int]]] = {}
        self.habit_graphs: list[dict[str, Any]] = []

    def page_part(self) -> RunInfo:
        """An empty record for one page, with this run's settings: a page
        writes only to its own part, which the run then merges (merge), so
        that pages read in other processes (--jobs) report the same way."""
        part = RunInfo()
        part.json, part.json_internal, part.habits = self.json, self.json_internal, self.habits
        return part

    def merge(self, part: RunInfo) -> None:
        """Add what a page's part (page_part) received: its graphs, meta
        records, axis names, PDFPOINTS_WHY lines and JSON and habit records.
        (The pages read, the pages that ran out and the warnings are the
        run's own: pipeline.extract_pages.)"""
        self.graphs += part.graphs
        self.graph_pages += part.graph_pages
        self.misread_pages += part.misread_pages
        self.meta += part.meta
        self.axis_names.update(part.axis_names)
        self.twin_names.update(part.twin_names)
        self.part_names.update(part.part_names)
        self.panel_names.update(part.panel_names)
        self.why += part.why
        self.json_graphs += part.json_graphs
        self.page_why.update(part.page_why)
        self.page_rules.update(part.page_rules)
        self.habit_graphs += part.habit_graphs


def graph_meta(pno: int, graphs: list[GraphOut], rows: list[Row]) -> list[MetaRecord]:
    """One record per graph for the --meta file: page and graph number,
    title, figure number and caption, the number of data points reported,
    and the values at the lowest and highest labelled tick of each axis."""
    counts: dict[int, int] = {}
    for r in rows:
        counts[r.graph] = counts.get(r.graph, 0) + 1
    out: list[MetaRecord] = []
    seen: dict[tuple[str, int], MetaRecord] = {}
    m: MetaRecord
    for g in graphs:
        grid = facet_grid(g)
        if grid is not None and g["no"] and (grid, g["no"]) in seen:
            # (the cells of a facet grid are one graph: the lowest and
            # highest ticks over its cells)
            m = seen[(grid, g["no"])]
            m["x_ticks"] = _wider(m["x_ticks"], tick_range(g["x"]))
            m["y_ticks"] = _wider(m["y_ticks"], tick_range(g["y"]))
            continue
        k2: Literal["x2", "y2"] | None = "y2" if "y2" in g else "x2" if "x2" in g else None
        m = {"page": pno, "graph": g["no"] or None, "title": g["title"],
             "figure": g.get("figure", ""), "caption": g.get("caption", ""),
             "tool": g.get("tool", ""), "tool_guess": g.get("tool_guess", ""),
             "points": counts.get(g["no"], 0), "x_ticks": tick_ends(g["x"]), "y_ticks": tick_ends(g["y"]),
             "axis2": "{} {}".format(k2[0], g["twin"]["sides"][1]) if k2 and "twin" in g else "",
             "axis2_ticks": tick_ends(g[k2]) if k2 else TickEnds(),
             # heat maps: what the tiles' value column holds (the colour bar's title)
             "value_name": g.get("value_name", "")}
        if "third" in g:
            # a ternary chart: its left side's scale, the z_coord column
            m["axis2"] = "z left"
            m["axis2_ticks"] = tick_ends(g["third"])
        out.append(m)
        if grid is not None:
            seen[(grid, g["no"])] = m
    return out


_TICK_AGREE = 0.02  # a labelled tick agrees with its value within 2% of the range


def tick_ends(axis: Axis) -> TickEnds:
    """tick_range, or category_range on a category axis."""
    return TickEnds(tick_range(axis), category_range(axis))


def _wider(ends: TickEnds, more: tuple[float, float] | None) -> TickEnds:
    """A scale's tick ends widened to take in another cell's (a facet
    grid's); names or unknown ends are kept."""
    if more is None or ends.numbers is None:
        return ends
    lo, hi = ends.numbers
    return TickEnds((min(lo, more[0]), max(hi, more[1])))


def category_range(axis: Axis) -> tuple[str, str] | None:
    """The first and last category along a category axis; None on a
    scale or an axis with no categories."""
    m = axis["map"]
    if m["kind"] != "nominal":
        return None
    pos = sorted(m["ticks"], key=lambda tv: tv[0])
    return (pos[0][1], pos[-1][1]) if pos else None


def tick_range(axis: Axis) -> tuple[float, float] | None:
    """The values of a scale's lowest and highest labelled ticks, with the
    axis multiplier (e.g. x10^-9) and offset (matplotlib's "+1e6",
    "1e-12+10e-1") applied; None if unknown or a category axis
    (category_range)."""
    m = axis["map"]
    if m["kind"] == "nominal":
        return None
    scale = 10.0 ** axis.get("multiplier", 0)
    off = axis.get("offset", 0.0)
    ticks = [(c, v) for c, v in axis.get("ticks", ())
             if isinstance(v, (int, float)) and not isinstance(v, bool)]
    if not ticks:
        return None
    vals = [v * scale + off for _, v in ticks]
    if m.get("n", len(ticks)) < len(ticks):
        # the fit set a misread label aside (e.g. "0.5" for -0.5): such a
        # tick's value comes from the mapping, rounded to the decimals of
        # the labels that fit
        mapped = [map_number(m, c) for c, _ in ticks]
        rng = m.get("range") or 1.0
        good = [abs(mv - (v * scale + off)) <= _TICK_AGREE * abs(rng) * scale for mv, v in zip(mapped, (v for _, v in ticks))]
        places = max((len(repr(float(v)).split(".")[1].rstrip("0")) for (c, v), ok in zip(ticks, good)
                      if ok and "e" not in repr(float(v))), default=6)
        vals = [v if ok else round(mv, min(places, 10))
                for v, mv, ok in zip(vals, mapped, good)]
    return min(vals), max(vals)
