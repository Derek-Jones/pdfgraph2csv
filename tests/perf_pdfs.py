"""perf_pdfs.py DIR: write the timing PDFs into DIR, for tests/perf.sh.

Each is a plain PDF written here (no plotting library), large in one way:

  scatter100k     one plot of 100 000 filled circles (four Bezier arcs each)
  panels50        50 small line plots, 10 by 5, each with its own axes
  line1m          one plot of a line of 1 000 000 vertices
  squares100k     one plot of 100 000 filled square markers
  errbars5k       one plot of 5 000 circles with capped error bars

Every plot has two axes with ticks and numeric tick labels (Helvetica),
so that the program finds a graph.  Points are pseudo-random from a fixed
seed: the same file every time.
"""

from __future__ import annotations

import os
import random
import sys
import zlib

K = 0.5523  # the Bezier circle constant


def _num(v: float) -> str:
    return f"{v:.2f}".rstrip("0").rstrip(".")


def _axes(out: list[str], x0: float, y0: float, w: float, h: float, xmax: float, ymax: float, size: float = 7) -> None:
    """Axes, 6 ticks each, labels 0 .. xmax and 0 .. ymax."""
    out.append("0 G 0.6 w")
    out.append(f"{_num(x0)} {_num(y0)} m {_num(x0 + w)} {_num(y0)} l S")
    out.append(f"{_num(x0)} {_num(y0)} m {_num(x0)} {_num(y0 + h)} l S")
    for i in range(6):
        x = x0 + w * i / 5
        y = y0 + h * i / 5
        out.append(f"{_num(x)} {_num(y0)} m {_num(x)} {_num(y0 - 3)} l S")
        out.append(f"{_num(x0)} {_num(y)} m {_num(x0 - 3)} {_num(y)} l S")
        xl, yl = _num(xmax * i / 5), _num(ymax * i / 5)
        out.append(f"BT /F1 {size} Tf {_num(x - size * 0.28 * len(xl))} {_num(y0 - 3 - size)} Td ({xl}) Tj ET")
        out.append(f"BT /F1 {size} Tf {_num(x0 - 5 - size * 0.56 * len(yl))} {_num(y - size * 0.35)} Td ({yl}) Tj ET")


def _circle(out: list[str], cx: float, cy: float, r: float) -> None:
    k = K * r
    out.append(f"{_num(cx + r)} {_num(cy)} m "
               f"{_num(cx + r)} {_num(cy + k)} {_num(cx + k)} {_num(cy + r)} {_num(cx)} {_num(cy + r)} c "
               f"{_num(cx - k)} {_num(cy + r)} {_num(cx - r)} {_num(cy + k)} {_num(cx - r)} {_num(cy)} c "
               f"{_num(cx - r)} {_num(cy - k)} {_num(cx - k)} {_num(cy - r)} {_num(cx)} {_num(cy - r)} c "
               f"{_num(cx + k)} {_num(cy - r)} {_num(cx + r)} {_num(cy - k)} {_num(cx + r)} {_num(cy)} c f")


def _write(path: str, content: str, size: tuple[int, int] = (612, 792)) -> None:
    data = zlib.compress(content.encode("latin-1"))
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        (f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {size[0]} {size[1]}] "
         f"/Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>").encode(),
        f"<< /Length {len(data)} /Filter /FlateDecode >>\nstream\n".encode() + data + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, o in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + o + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    with open(path, "wb") as f:
        f.write(out)


def scatter(n: int, square: bool = False) -> str:
    rnd = random.Random(1)
    out: list[str] = []
    x0, y0, w, h = 80, 200, 450, 400
    _axes(out, x0, y0, w, h, 100, 50)
    out.append("0.12 0.47 0.71 rg")
    for _ in range(n):
        cx, cy = x0 + rnd.uniform(0, w), y0 + rnd.uniform(0, h)
        if square:
            out.append(f"{_num(cx - 1.2)} {_num(cy - 1.2)} 2.4 2.4 re f")
        else:
            _circle(out, cx, cy, 1.3)
    return "\n".join(out)


def panels(cols: int = 5, rows: int = 10, n: int = 200) -> str:
    rnd = random.Random(2)
    out: list[str] = []
    w, h = 80, 45
    for r in range(rows):
        for c in range(cols):
            x0, y0 = 50 + c * 112, 700 - r * 70
            _axes(out, x0, y0, w, h, 10, 5, size=5)
            out.append("0.84 0.15 0.16 RG 0.5 w")
            pts = [(x0 + w * i / (n - 1), y0 + rnd.uniform(0.1, 0.9) * h) for i in range(n)]
            out.append(f"{_num(pts[0][0])} {_num(pts[0][1])} m " + " ".join(f"{_num(x)} {_num(y)} l" for x, y in pts[1:]) + " S")
    return "\n".join(out)


def line(n: int) -> str:
    rnd = random.Random(3)
    out: list[str] = []
    x0, y0, w, h = 80, 200, 450, 400
    _axes(out, x0, y0, w, h, 1000, 50)
    out.append("0.12 0.47 0.71 RG 0.3 w")
    y = h / 2
    parts = [f"{_num(x0)} {_num(y0 + y)} m"]
    for i in range(1, n):
        y = min(h, max(0, y + rnd.uniform(-2, 2)))
        parts.append(f"{x0 + w * i / (n - 1):.3f} {y0 + y:.3f} l")
    out.append(" ".join(parts) + " S")
    return "\n".join(out)


def errbars(n: int) -> str:
    rnd = random.Random(4)
    out: list[str] = []
    x0, y0, w, h = 80, 200, 450, 400
    _axes(out, x0, y0, w, h, 100, 50)
    for _ in range(n):
        cx, cy = x0 + rnd.uniform(5, w - 5), y0 + rnd.uniform(20, h - 20)
        e = rnd.uniform(3, 15)
        out.append("0 G 0.4 w")
        out.append(f"{_num(cx)} {_num(cy - e)} m {_num(cx)} {_num(cy + e)} l S")
        out.append(f"{_num(cx - 1.5)} {_num(cy - e)} m {_num(cx + 1.5)} {_num(cy - e)} l S")
        out.append(f"{_num(cx - 1.5)} {_num(cy + e)} m {_num(cx + 1.5)} {_num(cy + e)} l S")
        out.append("0.84 0.15 0.16 rg")
        _circle(out, cx, cy, 1.5)
    return "\n".join(out)


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    d = argv[1]
    os.makedirs(d, exist_ok=True)
    for name, make in (("scatter100k", lambda: scatter(100_000)),
                       ("squares100k", lambda: scatter(100_000, square=True)),
                       ("panels50", panels),
                       ("line1m", lambda: line(1_000_000)),
                       ("errbars5k", lambda: errbars(5_000))):
        _write(os.path.join(d, name + ".pdf"), make())
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
