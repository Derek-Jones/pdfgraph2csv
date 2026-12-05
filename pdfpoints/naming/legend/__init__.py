"""Legends: legend keys (a marker or line sample with a label to its right)
and the series names they give.  Split by kind: `keys` finds keys and
their labels (also numbered and numeric legends), `lines` reads the
legend of a line chart, `swatches` the oblong patches of a bar chart's
legend, `page` gathers the legends of a page (keys with unread names
too), and `namer` names each series from them.
"""

from .keys import find_legend  # noqa: F401 (the interface)
from .lines import legend_for_lines as legend_for_lines  # noqa: F401 (the interface)
from .namer import SeriesNamer as SeriesNamer  # noqa: F401 (the interface)
from .page import find_page_legend as find_page_legend  # noqa: F401 (the interface)
from .swatches import patch_swatches as patch_swatches  # noqa: F401 (the interface)
