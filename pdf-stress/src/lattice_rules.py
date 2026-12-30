"""lattice_rules.py: which panels are one graph (a lattice) - the user's
rules, as pdfgraph2csv's README.md has them, in one place: the truth of a
case (cases.build), the names a joined panel may go by and the readings
that agree with either truth (compare.lattices).

Each rule stands in RULES with a drawing or more it holds for, tried by
--selftest: a rule changed in README.md is changed here, and its line in
RULES with it.  --recompare judges stored cases by these rules, not by
those of the day they were drawn.
"""
from __future__ import annotations

import json
from collections import Counter
from typing import Any

import dims

Truth = dict[str, Any]

# routes whose text is always outlined: R's svg device (cairo) writes each
# glyph as a path (pdf-stress bundle 2026-12-15, CATEGORY_NAME of base-r/svg
# and ggplot2/svg)
OUTLINING_ROUTES = ("base-r/svg", "ggplot2/svg")
OVER_TITLES = ("title-left", "title-above")     # overlay: a title over each panel, its name
SAME_TITLE = "title-same"                       # one title on every panel names none of them
SAME_TITLES_MIN = 3                             # (over three panels or more: pdfpoints' _ONE_WORDS_MIN)
TITLES = ("title-in", *OVER_TITLES)             # a title of its own to each panel
GRID_LAYOUTS = ("grid2x2", "grid3x3", "grid2x6")
FIGURE_CONTEXTS = ("caption", "twocol")         # the panels are the whole of one numbered figure
# panels of their own sizes, with no lattice expected of them (pdfpoints
# reads facet-free as a grid of free columns: their values and words only)
NO_LATTICE_LAYOUTS = ("inset", "facet-free")


def titled(a: dict[str, str]) -> bool:
    """Has each panel a title over it?"""
    return a.get("overlay") in OVER_TITLES or a["layout"] == "row-headings"


def readable(a: dict[str, str], route: str) -> bool:
    """Can the titles be read (outlined ones cannot: seed 18's
    7f2275d17e80)?"""
    return a.get("tx") != "outlined" and route not in OUTLINING_ROUTES


def lattice_joined(a: dict[str, str], route: str, truths: list[Truth]) -> bool | None:
    """Are the panels one lattice (None: README.md does not say, neither
    reading is wrong)?  The rules, in the order they are asked; the dates
    are the user's."""
    fam, lay = dims.ROUTES[route][0], dims.KINDS[a["kind"]][1]
    mpl = fam in ("matplotlib", "seaborn")
    fixed = a.get("scales", "free") == "fixed"
    grid = a["layout"] in GRID_LAYOUTS
    rows, cols = grid or a["layout"] == "side2", grid or a["layout"] == "stack2"
    words = readable(a, route)

    # 1. ggplot2's strips name the panels: on number scales whatever their
    #    ranges (2026-12-17); on category axes a row shares its y names, a
    #    column its x names.
    #    (names that are numbers are drawn for each panel: often other
    #    numbers, but the same 25 years in both panels of seed 13's
    #    fcbc757cadd6 - and a heat map's rows are names of one set always)
    one_set = all(t.get("categories") == truths[0].get("categories") for t in truths)
    if fam == "ggplot2":
        # (other years a panel: names or numbers, as each panel shows them -
        # seed 25's 631e4b22d3f9, read as number scales under their strips)
        return True if lay in ("xy", "cat", "hcat") or fixed or a.get("names") != "numeric" or one_set or not cols else None

    # 2. matplotlib's sharex and sharey: panels labelled on the outer ones
    #    only are numbered - on number scales in any layout (2026-12-19), on
    #    category axes side by side.  (row-headings: each row under a heading
    #    is a lattice too, so rule 4 or neither.)
    #    One title over two panels: README.md does not say whether it names
    #    them (over three or more it does not).
    if fixed and mpl and a.get("overlay") == SAME_TITLE and words and len(truths) < SAME_TITLES_MIN:
        return None
    if fixed and mpl and a["layout"] != "row-headings" and (lay == "xy" or lay == "cat" and int(a["n"]) >= 2 and rows):
        return True

    if (titled(a) or a.get("overlay") in TITLES) and words and a.get("legend") == "above" and mpl:
        # (the legend printed over the title: named or not as the letters
        # can be told - seed 21's 9bf9a4d1506e)
        return None

    # 3. Titled panels on the same scales, two or more (2026-12-19).
    if fixed and words and a.get("overlay") in TITLES and a["layout"] != "row-headings":
        return True

    if titled(a) and words:
        if a.get("names") == "numeric" and lay in ("cat", "hcat") and not one_set:
            # (years under each panel, other years a panel: names or numbers,
            # as each panel shows them - seed 23's 697b8e504616)
            return None
        if a.get("tx") == "notounicode":
            # (named or not as the letters can be told from the font - seed
            # 20's 0e1b18c17cc2, titles run into the labels beside them)
            return None
        # 4. The panels that are the whole of one numbered figure, whatever
        #    their scales, told apart by their titles - one repeated is
        #    numbered, "Experiment 1 (2)" (2026-12-27).
        if a["ctx"] in FIGURE_CONTEXTS:
            return True
        # 5. With no numbered figure, a full grid of titled panels of one
        #    size (2026-12-27).  (Two side by side, or one over the other,
        #    stay apart.)
        if grid:
            return True
        # (rows of titled panels under a heading each: one graph a row, or
        # one for all)
        return None if a["layout"] == "row-headings" else False

    # 6. A title inside the plot is not said to name its panel, nor said
    #    not to, but for three or more in one row.
    if a.get("overlay") == "title-in" and words and grid:
        return None

    # 7. Panels nothing names apart, on scales of their own, stay apart.
    return None if a["layout"] == "row-headings" else False


def names_of(truths: list[Truth]) -> list[set[str]]:
    """What each panel's title may read: itself, and numbered in reading
    order where panels share it ("Experiment 1 (2)": rule 4)."""
    count = Counter(t.get("title") for t in truths)
    seen: Counter[str] = Counter()
    out = []
    for t in truths:
        title = t.get("title")
        if not title:
            out.append(set())
            continue
        seen[title] += 1
        out.append({title} | ({f"{title} ({seen[title]})"} if count[title] > 1 else set()))
    return out


def came_out_alike(readings: list[dict[str, Any]], truths: list[Truth]) -> bool:
    """Panels on scales of their own that came out the same, label for
    label: titled, one lattice by rule 3 (seed 13's 1e0f55d9975a, two panels
    of 0 ... 1e11); untitled, labelled below the lower one only, nothing on
    the page tells them from rule 2's (seed 25's 7f7b519472ee)."""
    labels = {json.dumps([((g.get("axes") or {}).get(k) or {}).get("labels", {}).get("texts") for k in ("x", "y")]) for g in readings}
    return len(labels) == 1 and "null" not in labels.pop()


def retell(case: dict[str, Any]) -> None:
    """The lattice truth of a stored case by the rules as they are now."""
    a, truths = case["factors"], case["expect"]["graphs"]
    if len(truths) < 2 or a["layout"] in ("single", *NO_LATTICE_LAYOUTS):
        return
    half = len(truths) // 2 if a["ctx"] == "two" else len(truths)
    joined = lattice_joined({**dims.DEFAULT, **a}, case["route"], truths[:half])
    for k, t in enumerate(truths):
        t.pop("lattice", None)
        if joined is not None:
            t["lattice"] = {"set": k // half, "joined": joined}


# (settings, joined): one drawing or more to each rule
RULES: list[tuple[str, bool | None]] = [
    ("route=ggplot2/cairo_pdf;kind=sc;layout=grid2x2", True),                                          # 1
    ("route=ggplot2/cairo_pdf;kind=heat;layout=grid2x2;names=numeric", None),
    ("route=matplotlib/pdf;kind=sc;layout=grid2x2;scales=fixed", True),                                # 2
    ("route=matplotlib/pdf;kind=bar;layout=side2;scales=fixed", True),
    ("route=matplotlib/pdf;kind=sc;layout=grid3x3;scales=fixed;overlay=title-same", True),
    ("route=matplotlib/pdf;kind=sc;layout=side2;scales=fixed;overlay=title-same", None),
    ("route=matplotlib/pdf;kind=bar;layout=stack2;scales=fixed;overlay=title-above", True),            # 3
    ("route=matplotlib/pdf;kind=sc;layout=side2;overlay=title-above;ctx=caption", True),               # 4
    ("route=matplotlib/pdf;kind=vio;layout=row-headings;n=1;ctx=twocol", True),
    ("route=matplotlib/pdf;kind=heat;layout=row-headings;n=3;ctx=caption", True),
    ("route=matplotlib/pdf;kind=sc;layout=grid2x2;overlay=title-above", True),                         # 5
    ("route=matplotlib/pdf;kind=sc;layout=grid2x2;overlay=title-above;titles=shared", True),
    ("route=matplotlib/pdf;kind=ln;layout=grid3x3;overlay=title-above;titles=none;n=3", True),
    ("route=base-r/pdf;kind=sc;layout=side2;overlay=title-above", False),
    ("route=matplotlib/pdf;kind=sc;layout=row-headings", None),
    ("route=matplotlib/pdf;kind=sc;layout=grid2x2;overlay=title-in", None),                            # 6
    ("route=matplotlib/pdf;kind=sc;layout=grid2x2", False),                                            # 7
    ("route=matplotlib/pdf;kind=sc;layout=side2;ctx=caption", False),
    ("route=matplotlib/pdf;kind=sc;layout=grid2x2;overlay=title-same", False),
    ("route=matplotlib/pdf;kind=sc;layout=grid2x2;overlay=title-above;tx=outlined", False),
    ("route=matplotlib/pdf;kind=sc;series=2;layout=grid2x2;overlay=title-above;legend=above", None),
]
