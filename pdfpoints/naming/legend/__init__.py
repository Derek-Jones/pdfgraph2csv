"""Legends: legend keys (a marker or line sample with a label to its right)
and the series names they give.  Split by kind: `keys` finds keys and
their labels (also numbered and numeric legends; the legend of a line
chart is read with the lines: charts/line_legend.py), `swatches` the oblong patches of a bar chart's
legend, `page` gathers the legends of a page (keys with unread names
too), `grey_keys` the names a grey legend gives by shape alone,
`two_parts` those of a legend with a part for shapes and one for colours,
and `namer` names each series from them.
"""

from .blocks import name_from_blocks as name_from_blocks
from .blocks import settle as settle
from .grey_keys import GreyKeys as GreyKeys
from .keys import find_legend  # noqa: F401 (the interface)
from .namer import SeriesNamer as SeriesNamer
from .page import caption_between as caption_between
from .page import caption_lines as caption_lines
from .page import find_page_legend as find_page_legend
from .swatches import heading_patches as heading_patches
from .swatches import lone_patches as lone_patches
from .swatches import patch_swatches as patch_swatches
from .two_parts import two_part_legend as two_part_legend
