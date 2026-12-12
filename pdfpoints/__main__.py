"""python3 -m pdfpoints plot.pdf  (same as pdfgraph2csv.py)"""

from .cli import main

# (guarded: a process reading pages, --jobs, imports this module again)
if __name__ == "__main__":
    main()
