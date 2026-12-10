"""The stages of the pipeline (pipeline.py runs them page by page):

  setup    scanned and turned pages
  text     reading the text
  graphs   axes and graphs
  symbols  marker symbols (FIND_RULES, GRAPH_RULES)
  charts   bars, line vertices, heat tiles, capped bars (CHART_RULES)
  titles   titles, captions, graph descriptions
  naming   naming the points (NAMING_STEPS)
  report   the record of why, axis titles, numbering

and `run.PageRun` holds what they produce for one page.
"""
