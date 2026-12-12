#!/usr/bin/env python3
"""Write tests/data/synthetic-runon-labels.pdf (standard library only):
tick labels run together with other words into one text, which only the
top-down reading of tick labels (pdfpoints/axes/tick_reading.py) reads.

Every graph holds the same six filled circles, at x 15, 27, 43, 58, 71,
87 and y 1.2, 2.5, 1.9, 3.7, 2.2, 4.4; y is labelled 0 ... 5 as usual.

Page 1
  1. x labels 0 ... 80 one per tick, the last one run together with a
     unit word: "100 req" (one text).
  2. x labels and the axis title one space apart in one Courier text:
     "10 20 30 40 50 60 70 80 90 (requests)", each number on its tick.
Page 2: the whole x label row in one text, numbers on the ticks
  1. after a word: "x: 10 20 ... 90" (Courier);
  2. before a word: "10 20 ... 90 seconds" (Helvetica): the row reads as
     no axis at all without the top-down reading (a bare tick row);
  3. between words: "time 10 20 ... 90 (s)" (Courier).
"""
import os

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")

POINTS = [(15, 1.2), (27, 2.5), (43, 1.9), (58, 3.7), (71, 2.2), (87, 4.4)]
WIDTHS = {"Helvetica": {**{d: 556 for d in "0123456789"}, " ": 278},
          "Courier": {ch: 600 for ch in "0123456789 "}}
FONT_KEY = {"Helvetica": "F1", "Courier": "F2"}
K = 0.5523               # Bezier circle constant


def width(s, font, size):
    """Advance of string s (only its digits and spaces are ever needed)."""
    return sum(WIDTHS[font].get(ch, 600) for ch in s) * size / 1000.0


def esc(s):
    return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def text(x, y, s, font="Helvetica", size=8.0):
    return f"BT /{FONT_KEY[font]} {size:g} Tf {x:.3f} {y:.3f} Td ({esc(s)}) Tj ET\n"


def circle(x, y, r=2.2):
    k = K * r
    pts = [(x + r, y), (x + r, y + k), (x + k, y + r), (x, y + r), (x - k, y + r), (x - r, y + k), (x - r, y),
           (x - r, y - k), (x - k, y - r), (x, y - r), (x + k, y - r), (x + r, y - k), (x + r, y)]
    f = [f"{a:.3f} {b:.3f}" for a, b in pts]
    curves = " ".join(f"{f[i]} {f[i + 1]} {f[i + 2]} c" for i in range(1, 13, 3))
    return f"{f[0]} m {curves} f\n"


def frame(x0, y0, w, h, xs):
    """The plot box, x ticks at xs, y ticks and labels 0 ... 5."""
    out = f"0.8 w {x0:.3f} {y0:.3f} {w:.3f} {h:.3f} re S\n"
    for x in xs:
        out += f"{x:.3f} {y0:.3f} m {x:.3f} {y0 - 4:.3f} l S\n"
    for v in range(6):
        y = y0 + v * h / 5
        out += f"{x0:.3f} {y:.3f} m {x0 - 4:.3f} {y:.3f} l S\n"
        s = str(v)
        out += text(x0 - 7 - width(s, "Helvetica", 8), y - 3, s)
    return out


def points(x_of, y0, h):
    return "".join(circle(x_of(vx), y0 + vy * h / 5) for vx, vy in POINTS)


def row_graph(y0, font, size, row):
    """A graph whose x labels are the numbers of the one text `row`,
    each centred on its tick."""
    x0, h = 100.0, 120.0
    x = x0 + 10
    xs, vals = [], []
    for w in row.split(" "):
        ww = width(w, font, size)
        if w.isdigit():
            vals.append(float(w))
            xs.append(x + ww / 2)
        x += ww + width(" ", font, size)
    sx = (xs[-1] - xs[0]) / (vals[-1] - vals[0])
    out = frame(x0, y0, xs[-1] - x0 + 15, h, xs)
    out += text(x0 + 10, y0 - 4 - size, row, font, size)
    return out + points(lambda v: xs[0] + (v - vals[0]) * sx, y0, h)


def page1():
    out = ""
    # graph 1: "100 req"
    x0, y0, w, h = 100.0, 480.0, 400.0, 220.0
    xs = [x0 + v * w / 100 for v in range(0, 101, 20)]
    out += frame(x0, y0, w, h, xs)
    for v, x in zip(range(0, 81, 20), xs):
        s = str(v)
        out += text(x - width(s, "Helvetica", 8) / 2, y0 - 13, s)
    out += text(xs[5] - width("100", "Helvetica", 8) / 2, y0 - 13, "100 req")
    out += text(x0 + w / 2 - 30, y0 - 30, "Load (requests)")
    out += points(lambda v: x0 + v * w / 100, y0, h)
    # graph 2: labels and title one space apart
    out += row_graph(160.0, "Courier", 12, "10 20 30 40 50 60 70 80 90 (requests)")
    return out


def page2():
    return (row_graph(620.0, "Courier", 12, "x: 10 20 30 40 50 60 70 80 90") +
            row_graph(420.0, "Helvetica", 10, "10 20 30 40 50 60 70 80 90 seconds") +
            row_graph(220.0, "Courier", 12, "time 10 20 30 40 50 60 70 80 90 (s)"))


def write_pdf(path):
    bodies = [page1().encode(), page2().encode()]
    n = len(bodies)
    # objects: 1 catalog, 2 pages, 3 4 fonts, then page and content pairs
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>",
            b"<< /Type /Pages /Kids [%s] /Count %d >>" % (
                b" ".join(b"%d 0 R" % (5 + 2 * i) for i in range(n)), n),
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Courier >>"]
    for i, body in enumerate(bodies):
        objs.append(b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
                    b"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents %d 0 R >>" % (6 + 2 * i))
        objs.append(b"<< /Length %d >>\nstream\n" % len(body) + body + b"\nendstream")
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, o in enumerate(objs, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    for off in offsets:
        out += b"%010d 00000 n \n" % off
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref)
    with open(path, "wb") as f:
        f.write(out)


if __name__ == "__main__":
    write_pdf(os.path.join(DATA, "synthetic-runon-labels.pdf"))
