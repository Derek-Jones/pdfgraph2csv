"""render_page.py: draw a page with no graph on it, for which the right
answer is "No vector graphics found" within the time and memory limits.

Usage: python3 -I render_page.py CASE.json OUT FORMAT
The kinds (dims.PAGE_KINDS; n is the page's size), each a page of the
user's that took long, or much memory, or was read as a graph:
- pflow: a flow chart of n boxes and diamonds joined by arrows, each with
  words in it;
- pclip: clip art, a shaded shape cut into 5 n thin filled slices;
- pscan: a scanned table of n rows, ruled, its figures traced outlines
  with ragged edges;
- pfont: n lines of text in a font whose code map names all 65,536 codes.
"""
import json
import math
import random
import sys

import pikepdf

W, H = 595.0, 842.0
MARGIN = 60.0
SLICES = 5              # pclip: slices for each of n
WORDS = ("check", "start", "result", "input", "read", "next", "stop", "value", "error", "retry", "write", "parse", "merge", "open", "close",
         "send", "wait", "build", "test", "store")
# the seven bars of a figure, in units of its width and half its height, and the bars of each digit
BARS = {"a": (0, 2, 1, 2), "b": (1, 1, 1, 2), "c": (1, 0, 1, 1), "d": (0, 0, 1, 0), "e": (0, 0, 0, 1), "f": (0, 1, 0, 2), "g": (0, 1, 1, 1)}
DIGITS = ("abcdef", "bc", "abged", "abgcd", "fgbc", "afgcd", "afgedc", "abc", "abcdefg", "abcfgd")


def show(x, y, size, words):
    return f"BT /F1 {size:g} Tf {x:.2f} {y:.2f} Td ({words}) Tj ET"


def flow(r, n):
    """n boxes and diamonds in columns of up to six, an arrow from each to
    the next and now and then to one beside it."""
    cols = max(1, math.ceil(n / 6)) if n <= 60 else math.ceil(math.sqrt(n / 2))
    rows = math.ceil(n / cols)
    dx, dy = (W - 2 * MARGIN) / cols, (H - 2 * MARGIN) / rows
    bw, bh = dx * 0.7, min(dy * 0.5, 40)
    size = max(2.0, min(9.0, bw / 7, bh / 2))
    out = ["0.8 w"]
    at = [(MARGIN + (k % cols + 0.5) * dx, H - MARGIN - (k // cols + 0.5) * dy) for k in range(n)]
    for k, (x, y) in enumerate(at):
        if r.random() < 0.25:
            out.append(f"1 1 0.8 rg {x - bw / 2:.2f} {y:.2f} m {x:.2f} {y + bh / 2:.2f} l {x + bw / 2:.2f} {y:.2f} l {x:.2f} {y - bh / 2:.2f} l h B")
        else:
            out.append(f"0.85 0.92 1 rg {x - bw / 2:.2f} {y - bh / 2:.2f} {bw:.2f} {bh:.2f} re B")
        word = r.choice(WORDS)
        out.append("0 g " + show(x - len(word) * size * 0.25, y - size * 0.3, size, word))
        for j, sideways in ((k + cols, False), (k + 1, True)):
            if j >= n or sideways and ((k + 1) % cols == 0 or r.random() < 0.6):
                continue
            x2, y2 = at[j]
            a = (x + bw / 2, y) if sideways else (x, y - bh / 2)
            b = (x2 - bw / 2, y2) if sideways else (x2, y2 + bh / 2)
            out.append(f"{a[0]:.2f} {a[1]:.2f} m {b[0]:.2f} {b[1]:.2f} l S")
            tip = ((-4, 2), (-4, -2)) if sideways else ((-2, 4), (2, 4))
            out.append(f"{b[0]:.2f} {b[1]:.2f} m " + " ".join(f"{b[0] + u:.2f} {b[1] + v:.2f} l" for u, v in tip) + " h f")
    return out


def clip_art(r, n):
    """A shaded blob in thin slices from its foot to its top, each filled in
    a shade of its own."""
    many = SLICES * n
    waves = [(r.uniform(0.02, 0.12), r.randint(2, 7), r.uniform(0, 6)) for _ in range(4)]

    def half(t):
        return 150 * math.sqrt(max(0.0, 1 - (2 * t - 1) ** 2)) * (1 + sum(a * math.sin(k * 3.1416 * t + p) for a, k, p in waves)) + 1
    out = []
    for i in range(many):
        t0, t1 = i / many, (i + 1) / many
        y0, y1 = 220 + 400 * t0, 220 + 400 * t1
        a, b = half(t0), half(t1)
        c = 0.35 + 0.5 * t0
        out.append(f"{c:.3f} {0.8 * c:.3f} {1 - c:.3f} rg {W / 2 - a:.3f} {y0:.3f} m {W / 2 - b:.3f} {y1:.3f} l "
                   f"{W / 2 + b:.3f} {y1:.3f} l {W / 2 + a:.3f} {y0:.3f} l h f")
    return out


def scan(r, n):
    """A ruled table of n rows and six columns, each figure an outline
    traced with ragged edges, as a scanner's software leaves it."""
    dy = min(18.0, (H - 2 * MARGIN) / (n + 1))
    dx = (W - 2 * MARGIN) / 6
    w, h = dy * 0.28, dy * 0.25
    out = ["0 g"]

    def ragged(x0, y0, x1, y1, thick):
        pts = []
        horizontal = y0 == y1
        for side in (1, -1):
            for s in range(5) if side == 1 else range(4, -1, -1):
                f = s / 4
                off = side * thick * r.uniform(0.35, 0.65)
                pts.append((x0 + (x1 - x0) * f + (0 if horizontal else off), y0 + (y1 - y0) * f + (off if horizontal else 0)))
        return " ".join(f"{x:.2f} {y:.2f} {'l' if i else 'm'}" for i, (x, y) in enumerate(pts)) + " h"
    for row in range(n):
        y = H - MARGIN - (row + 1) * dy
        for col in range(6):
            x = MARGIN + col * dx + 8
            for digit in str(r.randint(1, 9999)):
                out.append(" ".join(ragged(x + BARS[b][0] * w, y + BARS[b][1] * h, x + BARS[b][2] * w, y + BARS[b][3] * h, dy * 0.07)
                                    for b in DIGITS[int(digit)]) + " f")
                x += w * 1.6
    for row in (0, 1, n + 1):
        y = H - MARGIN - row * dy + dy * 0.75
        out.append(ragged(MARGIN, y, W - MARGIN, y, 1.0) + " f")
    return out


def text(r, n):
    size = min(11.0, (H - 2 * MARGIN) / n / 1.2)
    out = []
    for k in range(n):
        line = " ".join(r.choice(WORDS) for _ in range(12))
        codes = "".join(f"{ord(c):04x}" for c in line)
        out.append(f"BT /F2 {size:g} Tf {MARGIN:g} {H - MARGIN - (k + 1) * 1.2 * size:.2f} Td <{codes}> Tj ET")
    return out


def wide_font(pdf):
    """Helvetica by two-byte codes, its ToUnicode map naming each of the
    65,536 codes on a line of its own."""
    lines = ["/CIDInit /ProcSet findresource begin", "12 dict begin", "begincmap", "/CMapName /Wide def", "/CMapType 2 def",
             "1 begincodespacerange", "<0000> <FFFF>", "endcodespacerange"]
    for start in range(0, 65536, 100):
        codes = range(start, min(65536, start + 100))
        lines += [f"{len(codes)} beginbfchar", *(f"<{c:04X}> <{c if not 0xD800 <= c < 0xE000 else 0xFFFD:04X}>" for c in codes), "endbfchar"]
    lines += ["endcmap", "CMapName currentdict /CMap defineresource pop", "end", "end"]
    name = pikepdf.Name
    down = pdf.make_indirect(pikepdf.Dictionary(
        Type=name.Font, Subtype=name.CIDFontType2, BaseFont=name.Helvetica, DW=500,
        CIDSystemInfo=pikepdf.Dictionary(Registry=pikepdf.String("Adobe"), Ordering=pikepdf.String("Identity"), Supplement=0),
        FontDescriptor=pdf.make_indirect(pikepdf.Dictionary(
            Type=name.FontDescriptor, FontName=name.Helvetica, Flags=32, FontBBox=[-166, -225, 1000, 931], ItalicAngle=0,
            Ascent=718, Descent=-207, CapHeight=718, StemV=88))))
    return pdf.make_indirect(pikepdf.Dictionary(
        Type=name.Font, Subtype=name.Type0, BaseFont=name.Helvetica, Encoding=name("/Identity-H"),
        DescendantFonts=[down], ToUnicode=pdf.make_stream("\n".join(lines).encode())))


def main():
    with open(sys.argv[1]) as f:
        case = json.load(f)
    kind, n = case["data"]["kind"], int(case["factors"]["n"])
    r = random.Random(case["data"]["graphs"][0]["seed"])
    ops = {"pflow": flow, "pclip": clip_art, "pscan": scan, "pfont": text}[kind](r, n)
    pdf = pikepdf.new()
    page = pdf.add_blank_page(page_size=(W, H))
    fonts = pikepdf.Dictionary(F1=pdf.make_indirect(pikepdf.Dictionary(
        Type=pikepdf.Name.Font, Subtype=pikepdf.Name.Type1, BaseFont=pikepdf.Name.Helvetica)))
    if kind == "pfont":
        fonts["/F2"] = wide_font(pdf)
    page.obj.Resources = pikepdf.Dictionary(Font=fonts)
    page.obj.Contents = pdf.make_stream("\n".join(ops).encode("latin-1"))
    pdf.save(sys.argv[2])


if __name__ == "__main__":
    main()
