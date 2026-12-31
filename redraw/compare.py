#!/usr/bin/env python3
"""How like the original a redrawn graph is (redraw.py), graph by graph.

    compare.py FILE.pdf FILE.json FILE-redrawn.pdf [--png DIR]

One line a graph: how much of the original's ink within the plot has ink of
its colour in the redrawing ("kept"), how much of the redrawing's has in the
original ("true"), both within two pixels at 100 dots an inch; and how far, in
points, the redrawn points are from where pdfgraph2csv found them ("off": the
largest distance along an axis of numbers).  --png DIR: the two side by side.

Needs numpy, Pillow and pdftoppm (poppler-utils).
"""
from __future__ import annotations

import argparse
import functools
import os
import subprocess
import sys
import tempfile
from typing import Any

import numpy as np
from PIL import Image, ImageDraw

import redraw

_DPI = 100
_SHOWN_DPI = 170        # of the --png pictures
_NEAR = 2              # pixels
_ALIKE = 90            # the largest difference of a colour's red, green or blue
_INK = 40              # ink differs from the ground by more


@functools.lru_cache(maxsize=6)
def page_picture(pdf: str, page: int, dpi: int = _DPI) -> Image.Image:
    with tempfile.TemporaryDirectory() as d:
        subprocess.run(["pdftoppm", "-r", str(dpi), "-f", str(page), "-l", str(page), "-singlefile", "-png", pdf, os.path.join(d, "p")],
                       check=True, stderr=subprocess.DEVNULL)
        with Image.open(os.path.join(d, "p.png")) as im:
            return im.convert("RGB")


def page_turn(pdf: str, page: int) -> int:
    """The page's own /Rotate."""
    told = subprocess.run(["pdfinfo", "-f", str(page), "-l", str(page), pdf], capture_output=True, text=True, errors="replace", check=False).stdout
    return next((int(ln.split()[-1]) for ln in told.splitlines() if ln.startswith("Page") and " rot:" in ln), 0)


def page_corner(pdf: str, page: int) -> tuple[float, float]:
    """The lower left corner of what is shown of the page: places in the
    output are measured from the page's own zero, which may lie outside."""
    told = subprocess.run(["pdfinfo", "-box", "-f", str(page), "-l", str(page), pdf], capture_output=True, text=True, errors="replace", check=False).stdout
    return next(((float(ln.split()[-4]), float(ln.split()[-3])) for ln in told.splitlines() if "MediaBox:" in ln), (0.0, 0.0))


def crop(im: Image.Image, box: tuple[float, ...], height: float, dpi: int = _DPI) -> Image.Image:
    s = dpi / 72
    x0, y0, x1, y1 = box
    left, top = round(x0 * s), round((height - y1) * s)
    size = max(round(x1 * s) - left, 2), max(round((height - y0) * s) - top, 2)
    out = Image.new("RGB", size, "white")       # (white beyond the page)
    out.paste(im, (-left, -top))
    return out


def ink(a: np.ndarray) -> np.ndarray:
    """The pixels that are not the ground (the commonest colour)."""
    flat = a.reshape(-1, 3)
    codes = (flat[:, 0].astype(int) << 16) | (flat[:, 1].astype(int) << 8) | flat[:, 2]
    ground = flat[np.argmax(codes == np.bincount(codes).argmax())].astype(int)
    return np.abs(a.astype(int) - ground).max(axis=2) > _INK


def found(a: np.ndarray, b: np.ndarray) -> tuple[int, int]:
    """Of the ink of picture a: how many pixels, and how many have ink of
    about their colour near them in b."""
    ma, mb = ink(a), ink(b)
    hit = np.zeros(ma.shape, bool)
    h, w = ma.shape
    wide = np.pad(b.astype(int), ((_NEAR, _NEAR), (_NEAR, _NEAR), (0, 0)))
    wm = np.pad(mb, _NEAR)
    for dy in range(2 * _NEAR + 1):
        for dx in range(2 * _NEAR + 1):
            near = wide[dy:dy + h, dx:dx + w]
            hit |= wm[dy:dy + h, dx:dx + w] & (np.abs(near - a).max(axis=2) <= _ALIKE)
    return int(ma.sum()), int((ma & hit).sum())


def farthest(d: redraw.Drawing) -> float:
    """The largest distance, points, between a point's place by its value
    and where it was found."""
    worst = 0.0
    if d.g.record.get("kind") in ("polar", "radar", "ternary", "parallel"):
        return worst
    for r in d.g.rows:
        for axis in "xy":
            s, own = d.scale(r, axis), r.get(f"pdf_{axis}")
            if s is None or s.kind == "category" or own is None or r.get("legend_key") or str(r.get("symbol", "")).startswith("box") and axis == "x":
                continue
            at = d.at(r, axis)
            if at is not None:
                worst = max(worst, abs(at - own))
    return worst


def main() -> int:
    ap = argparse.ArgumentParser(description="How like the original a redrawn graph is.")
    ap.add_argument("pdf")
    ap.add_argument("json")
    ap.add_argument("redrawn")
    ap.add_argument("--png", metavar="DIR")
    args = ap.parse_args()
    graphs = [g for g in redraw.read_json(args.json) if g.in_place]
    pages = sorted({redraw.page_key(g) for g in graphs})
    name = os.path.splitext(os.path.basename(args.pdf))[0]
    ax: Any = redraw.Figure().add_axes((0, 0, 1, 1))
    for g in graphs:
        a, b = page_picture(args.pdf, g.page), page_picture(args.redrawn, pages.index(redraw.page_key(g)) + 1)
        a = a.rotate(page_turn(args.pdf, g.page) - g.turn, expand=True)
        x0, y0, x1, y1 = g.box
        height = g.size[1]
        dx, dy = page_corner(args.pdf, g.page) if not g.turn else (0.0, 0.0)
        pa = np.asarray(crop(a, (x0 - 1 - dx, y0 - 1 - dy, x1 + 1 - dx, y1 + 1 - dy), height))
        pb = np.asarray(crop(b, (x0 - 1, y0 - 1, x1 + 1, y1 + 1), b.height * 72 / _DPI))
        h, w = min(pa.shape[0], pb.shape[0]), min(pa.shape[1], pb.shape[1])
        pa, pb = pa[:h, :w], pb[:h, :w]
        n, kept = found(pa, pb)
        m, true = found(pb, pa)
        off = farthest(redraw.Drawing(ax, g))
        kinds = "+".join(sorted({str(s.get("symbol")) for s in g.record["points"]["symbols"]}))[:60]
        print(f"{name}\t{g.page}\t{g.number}\t{g.record.get('graph_on_page', 1)}\t{kept / n if n else 1:.2f}\t{true / m if m else 1:.2f}\t{off:.2f}\t{g.record.get('kind')}\t{kinds}")
        if args.png:
            pad = 0.22 * max(x1 - x0, y1 - y0)
            wide = (max(x0 - pad, 0), max(y0 - pad, 0), min(x1 + pad, g.size[0] + dx), min(y1 + pad, g.size[1] + dy))
            there = pages.index(redraw.page_key(g)) + 1
            shown = (page_picture(args.pdf, g.page, _SHOWN_DPI).rotate(page_turn(args.pdf, g.page) - g.turn, expand=True),
                     page_picture(args.redrawn, there, _SHOWN_DPI))
            both = [crop(shown[0], (wide[0] - dx, wide[1] - dy, wide[2] - dx, wide[3] - dy), height, _SHOWN_DPI), crop(shown[1], wide, shown[1].height * 72 / _SHOWN_DPI, _SHOWN_DPI)]
            sheet = Image.new("RGB", (both[0].width * 2 + 12, both[0].height + 14), "white")
            sheet.paste(both[0], (0, 14))
            sheet.paste(both[1], (both[0].width + 12, 14))
            pen = ImageDraw.Draw(sheet)
            pen.text((2, 1), f"{name} p{g.page} g{g.number} kept {kept / n if n else 1:.2f} true {true / m if m else 1:.2f} off {off:.1f}", fill="red")
            pen.line((both[0].width + 6, 14, both[0].width + 6, sheet.height), fill="#bbbbbb")
            os.makedirs(args.png, exist_ok=True)
            sheet.save(os.path.join(args.png, f"{name}_{g.page}_{g.record.get('graph_on_page', 1)}.png"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
