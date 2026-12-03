"""What to report, from the command line (pipeline.Options)."""

from __future__ import annotations


class Options:
    """What to report (from the command line)."""

    def __init__(self, inside_only: bool = False, max_frac: float = 0.1, debug: bool = False, exclude_legend: bool = False,
                 errbars: bool = False, heatmap: bool = False) -> None:
        self.inside_only = inside_only        # drop symbols outside the axes box
        self.max_frac = max_frac              # largest marker, as part of the plot
        self.debug = debug                    # axis details on stderr
        self.exclude_legend = exclude_legend  # drop legend-key markers
        self.errbars = errbars                # low/high ends of error bars
        self.heatmap = heatmap                # markers valued by a colour bar
