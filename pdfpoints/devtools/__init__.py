"""Developer tools: none of them is loaded in a normal run.

- margins.py: the threshold margin recorder (PDFPOINTS_MARGINS), which
  rewrites the modules as they load; margins_report.py summarises its files.
- roles.py: the role record (PDFPOINTS_ROLES), an observer of the pages;
  roles_report.py summarises its files.
- scaled.py: thresholds worked out page by page from other thresholds and
  the page's sizes (PDFPOINTS_SCALED).
"""
