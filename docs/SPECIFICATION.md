# pdfgraph2csv — specification for a new implementation

This document specifies a program that extracts the data values of the
points plotted in graphs drawn as vector graphics in PDF files. It is
written for a coding agent building a new version from scratch. It records
what the program must do, the rules that were found to work, the problems
met while building the current version, and how to test the result.

The current implementation (Python, package `pdfpoints`, about 7,000 lines)
is a working reference: where this document gives a rule with numbers, those
numbers come from it and are known to pass the regression corpus. Where it
says *should*, a better method is welcome if the corpus still passes.

Contents (one file per stage, in `docs/spec/`; the section numbers run
through them all, and "section 12.2" means section 12.2 of the file that
holds section 12):

1. [Purpose and scope](spec/overview.md#1-purpose-and-scope)
2. [Deliverables](spec/overview.md#2-deliverables)
3. [Command-line interface](spec/overview.md#3-command-line-interface)
4. [Output files](spec/overview.md#4-output-files)
5. [Processing pipeline](spec/overview.md#5-processing-pipeline)
6. [Opening the file](spec/reading.md#6-opening-the-file)
7. [Executing the drawing operators](spec/reading.md#7-executing-the-drawing-operators)
8. [Text](spec/text.md#8-text)
9. [Axes](spec/axes.md#9-axes)
10. [Graphs](spec/graphs.md#10-graphs)
11. [Marker symbols](spec/marks.md#11-marker-symbols)
12. [Bars and lines](spec/charts.md#12-bars-and-lines)
13. [Legends and series names](spec/naming.md#13-legends-and-series-names)
14. [Titles and figure captions](spec/text.md#14-titles-and-figure-captions)
15. [The program that drew a graph](spec/output.md#15-the-program-that-drew-a-graph)
16. [Number precision](spec/output.md#16-number-precision)
17. [Robustness and performance](spec/robustness.md#17-robustness-and-performance)
18. [Problems met while building the current version](spec/robustness.md#18-problems-met-while-building-the-current-version)
19. [Regression testing](spec/testing.md#19-regression-testing)
20. [Acceptance criteria](spec/testing.md#20-acceptance-criteria)
21. [Appendices](spec/testing.md#21-appendices)

The regression corpus is listed in [CORPUS.md](CORPUS.md).
