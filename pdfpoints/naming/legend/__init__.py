"""Legends: legend keys (a marker or line sample with a label to its right)
and the series names they give.  Split by kind: `keys` finds keys and
their labels (also numbered and numeric legends; the legend of a line
chart is read with the lines: charts/line_legend.py), `swatches` the oblong patches of a bar chart's
legend, `page` gathers the legends of a page (keys with unread names
too), `grey_keys` the names a grey legend gives by shape alone, and
`namer` names each series from them.
"""

from .grey_keys import GreyKeys as GreyKeys
from .keys import find_legend  # noqa: F401 (the interface)
from .namer import SeriesNamer as SeriesNamer
from .page import find_page_legend as find_page_legend
from .swatches import heading_patches as heading_patches
from .swatches import patch_swatches as patch_swatches
