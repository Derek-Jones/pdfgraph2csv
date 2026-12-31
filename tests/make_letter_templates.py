#!/usr/bin/env python3
"""Generate pdfpoints/letter_shapes.txt: the moments of the letters' parts
(pdfpoints/letterforms.py) in the fonts figures are set in.

    python3 tests/make_letter_templates.py [PDF ...] > pdfpoints/letter_shapes.txt
    python3 tests/make_letter_templates.py --add > new.txt && mv new.txt pdfpoints/letter_shapes.txt

With --add the shapes there stay as they are, and the characters of CHARS
they lack are added in the fonts of FILES.

Needs fontTools and the fonts of FILES; the fonts of NAMED, which cannot
be had as files, are measured in the PDFs given that embed them.  Only
numbers are kept (areas, centres, moments), no outlines.
"""
from __future__ import annotations

import collections
import io
import os
import re
import sys
from collections.abc import Iterable
from typing import Any

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from fontTools import agl
from fontTools.pens.basePen import BasePen
from fontTools.ttLib import TTFont

CHARS = [chr(c) for c in range(33, 127)] + list("\u2212\u2013\u2014\u2018\u2019\u201c\u201d\u00b0\u00b5\u00b1\u00d7\u00b7\u2022"
                                                 "\u03b1\u03b2\u03b3\u03b4\u03b5\u03b8\u03ba\u03bb\u03bc\u03c0\u03c1\u03c3\u03c4\u03c6\u03c9"
                                                 "\u0394\u03a3\u03a9\u00e4\u00f6\u00fc\u00e9\u00e8\u00df\ufb01\ufb02\ufb00\u2264\u2265"
                                                 "\u00ef\u00eb\u00e2\u00ea\u00ee\u00f4\u00fb\u00e1\u00ed\u00f3\u00fa\u00e0\u00ec\u00f2\u00f9"
                                                 "\u00e7\u00f1\u00e5\u00f8\u00e6\u0153\u00e3\u00f5\u00fd\u00ff\u00c4\u00d6\u00dc\u00c9\u00c8\u00c0"
                                                 "\u00c7\u00d1\u00c5\u00d8\u00c6\u0142\u0161\u017e\u010d\u0107\u0159")
D = "/usr/share/fonts/"
FILES = [
    "truetype/dejavu/DejaVuSans.ttf", "truetype/dejavu/DejaVuSans-Bold.ttf", "truetype/dejavu/DejaVuSans-Oblique.ttf",
    "truetype/dejavu/DejaVuSerif.ttf", "truetype/dejavu/DejaVuSansMono.ttf",
    "truetype/liberation/LiberationSans-Regular.ttf", "truetype/liberation/LiberationSans-Bold.ttf",
    "truetype/liberation/LiberationSans-Italic.ttf", "truetype/liberation/LiberationSerif-Regular.ttf",
    "truetype/liberation/LiberationSerif-Bold.ttf", "truetype/liberation/LiberationSerif-Italic.ttf",
    "opentype/urw-base35/NimbusSans-Regular.otf", "opentype/urw-base35/NimbusSans-Bold.otf",
    "opentype/urw-base35/NimbusSans-Italic.otf", "opentype/urw-base35/NimbusRoman-Regular.otf",
    "opentype/urw-base35/NimbusRoman-Bold.otf", "opentype/urw-base35/NimbusRoman-Italic.otf",
    "truetype/crosextra/Carlito-Regular.ttf",
]
# (another file's Latin letters, by the name of the font they are:
# 1-s2.0-S2001037021003627-main page 4's 27 names, in Droid Serif, the older Noto Serif)
# (and gnuplot's Greek letters: pellegrin2021-042's delta and kappa)
# (and from TeX's fonts, a path from the root: pellegrin2021-042's "(a)" to "(h)", in Computer Modern Roman 5)
BORROWED = {"NotoSerif-Regular": "truetype/noto-scripts/NotoSerifTibetan-Regular.ttf",
            "Symbol": "/usr/share/texlive/texmf-dist/fonts/type1/urw/symbol/usyr.pfb",
            "CMR5": "/usr/share/texmf/fonts/opentype/public/lm/lmroman5-regular.otf"}
# (their names in PDFs, as few subsets as hold their letters)
NAMED = ["ArialMT", "Arial-BoldMT", "Helvetica", "Helvetica-Bold", "HelveticaNeue", "HelveticaNeue-Light", "Calibri", "Calibri-Bold",
         "TimesNewRomanPSMT", "TimesNewRomanPS-BoldMT", "TimesNewRomanPS-ItalicMT", "Times-Roman", "Times-Bold", "Times-Italic",
         "CMR10", "CMR8", "CMR7", "CMR12", "CMMI10", "CMBX10", "CMTI10", "CMSS10", "LMRoman10-Regular", "LMRoman8-Regular",
         "LinLibertineT", "LinBiolinumT", "URWPalladioL-Roma", "MyriadPro-Regular", "MyriadPro-Semibold", "MyriadPro-Bold",
         "Cambria", "Verdana", "Tahoma", "Roboto-Regular", "OpenSans", "Lato-Regular", "SegoeUI"]
STEPS = 16


class Polygons(BasePen):
    """The contours of a glyph, its curves flattened."""

    def __init__(self, glyphs: Any) -> None:
        super().__init__(glyphs)
        self.polys: list[list[tuple[float, float]]] = []

    def _moveTo(self, p: Any) -> None:
        self.polys.append([p])

    def _lineTo(self, p: Any) -> None:
        self.polys[-1].append(p)

    def _curveToOne(self, a: Any, b: Any, c: Any) -> None:
        p = self.polys[-1][-1]
        for k in range(1, STEPS + 1):
            t = k / STEPS
            u = 1 - t
            self.polys[-1].append(tuple(u ** 3 * p[i] + 3 * u * u * t * a[i] + 3 * u * t * t * b[i] + t ** 3 * c[i] for i in (0, 1)))


def box(poly: list[tuple[float, float]]) -> tuple[float, float, float, float]:
    xs, ys = [q[0] for q in poly], [q[1] for q in poly]
    return min(xs), min(ys), max(xs), max(ys)


def parts(polys: list[list[tuple[float, float]]]) -> list[list[list[tuple[float, float]]]]:
    """Outer contours with the contours inside them, as outlined_text's
    group_glyphs puts them together."""
    ps = sorted(((box(p), p) for p in polys if len(p) > 2), key=lambda q: -(q[0][2] - q[0][0]) * (q[0][3] - q[0][1]))
    out: list[tuple[Any, list[Any]]] = []
    for b, p in ps:
        for ob, group in out:
            if ob[0] - 1e-6 <= b[0] and ob[1] - 1e-6 <= b[1] and b[2] <= ob[2] + 1e-6 and b[3] <= ob[3] + 1e-6:
                group.append(p)
                break
        else:
            out.append((b, [p]))
    return [g for _, g in out]


def rows(char: str, polys: list[list[tuple[float, float]]], upm: float, adv: float) -> list[list[int]]:
    from pdfpoints.letterforms import moments
    groups = parts([[(x / upm, y / upm) for x, y in p] for p in polys])
    out = []
    for k, g in enumerate(groups):
        m = moments(g)
        if m is None:
            return []
        out.append([ord(char), k, len(groups), len(g) - 1, round(adv / upm / 1e-3), round(m[0] / 1e-5), round(m[1] / 1e-3), round(m[2] / 1e-3),
                    *(round(v / 5e-4) for v in m[3:])])
    return out


def font_rows(glyphs: Any, names: Iterable[tuple[str, str]], upm: float) -> dict[str, list[list[int]]]:
    """{character: its parts' rows}."""
    out: dict[str, list[list[int]]] = {}
    for char, name in names:
        if char in out or char not in CHARS:
            continue
        try:
            pen = Polygons(glyphs)
            g = glyphs[name]
            g.draw(pen)
            r = rows(char, pen.polys, upm, float(g.width))
        except Exception:  # noqa: BLE001, S112 - a damaged glyph is left out
            continue
        if r:
            out[char] = r
    return out


def from_file(path: str) -> dict[str, list[list[int]]]:
    if path.endswith(".pfb"):
        from fontTools.t1Lib import T1Font
        t = T1Font(path)
        t.parse()
        glyphs = t.getGlyphSet()
        return font_rows(glyphs, [(c, n) for c in CHARS if (n := agl.UV2AGL.get(ord(c), "")) in glyphs and "\u0370" < c < "\u0400"], 1000.0)
    f = TTFont(path)
    cmap = f.getBestCmap()
    return font_rows(f.getGlyphSet(), [(c, cmap[ord(c)]) for c in CHARS if ord(c) in cmap], f["head"].unitsPerEm)


def to_unicode(stream: bytes) -> dict[int, str]:
    out: dict[int, str] = {}
    txt = stream.decode("latin-1")
    for body in re.findall(r"beginbfchar(.*?)endbfchar", txt, re.DOTALL):
        for a, b in re.findall(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", body):
            out[int(a, 16)] = bytes.fromhex(b).decode("utf-16-be", "replace")
    for body in re.findall(r"beginbfrange(.*?)endbfrange", txt, re.DOTALL):
        for a, b, c in re.findall(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", body):
            for k in range(int(a, 16), min(int(b, 16), int(a, 16) + 512) + 1):
                out[k] = chr(int(c[-4:], 16) + k - int(a, 16))
    return out


def from_pdfs(paths: list[str]) -> dict[str, dict[str, list[list[int]]]]:
    """{font name: {character: rows}}, a character's rows the ones most of
    the PDFs that embed it agree on."""
    import pikepdf
    from fontTools.cffLib import CFFFontSet
    from fontTools.t1Lib import T1Font
    seen: dict[str, dict[str, collections.Counter[tuple[tuple[int, ...], ...]]]] = {}
    for path in paths:
        try:
            pdf = pikepdf.open(path)
        except Exception:  # noqa: BLE001, S112 - (an unreadable file)
            continue
        for o in pdf.objects:
            try:
                if not isinstance(o, pikepdf.Dictionary) or o.get("/Type") != "/Font" or "/FontDescriptor" not in o and "/DescendantFonts" not in o:
                    continue
                base = re.sub(r"^[A-Z]{6}\+", "", str(o.get("/BaseFont", "")).lstrip("/"))
                if base not in NAMED:
                    continue
                two = "/DescendantFonts" in o
                fd = (o.DescendantFonts[0] if two else o).FontDescriptor
                got: dict[str, list[list[int]]] = {}
                if "/FontFile2" in fd and "/ToUnicode" in o:
                    f = TTFont(io.BytesIO(fd.FontFile2.read_bytes()), lazy=True)
                    tu = to_unicode(o.ToUnicode.read_bytes())
                    order = f.getGlyphOrder()
                    if two and "/Identity-H" == str(o.get("/Encoding")):
                        names = [(u, order[c]) for c, u in tu.items() if len(u) == 1 and c < len(order)]
                    elif "cmap" in f:
                        cm: dict[int, str] = {}
                        for t in f["cmap"].tables:
                            cm.update({(k & 0xFF): v for k, v in t.cmap.items() if t.platformID != 3 or k >= 0xF000 or k < 256})
                        names = [(u, cm[c]) for c, u in tu.items() if len(u) == 1 and c in cm]
                    else:
                        continue
                    got = font_rows(f.getGlyphSet(), names, f["head"].unitsPerEm)
                elif "/FontFile3" in fd and not two:
                    cff = CFFFontSet()
                    cff.decompile(io.BytesIO(fd.FontFile3.read_bytes()), None)
                    cs = cff[0].CharStrings
                    got = cff_rows({n: cs[n] for n in list(cs.keys())})
                elif "/FontFile" in fd:
                    t1 = T1Font.__new__(T1Font)
                    t1.data, t1.encoding = fd.FontFile.read_bytes(), "ascii"
                    t1.parse()
                    got = cff_rows(t1.getGlyphSet())
                for c, r in got.items():
                    seen.setdefault(base, {}).setdefault(c, collections.Counter())[tuple(tuple(v) for v in r)] += 1
            except Exception:  # noqa: BLE001, S112 - (a damaged font is left out)
                continue
    return {n: {c: [list(v) for v in cnt.most_common(1)[0][0]] for c, cnt in chars.items()} for n, chars in seen.items()}


def cff_rows(glyphs: Any) -> dict[str, list[list[int]]]:
    out: dict[str, list[list[int]]] = {}
    for name in sorted(glyphs.keys()):
        u = agl.toUnicode(name)
        if len(u) != 1 or u not in CHARS or u in out:
            continue
        try:
            pen = Polygons(None)
            glyphs[name].draw(pen)
            r = rows(u, pen.polys, 1000.0, float(glyphs[name].width))
        except Exception:  # noqa: BLE001, S112 - (a damaged glyph)
            continue
        if r:
            out[u] = r
    return out


def added() -> list[tuple[str, dict[str, list[list[int]]]]]:
    """The fonts of pdfpoints/letter_shapes.txt as they are, with the
    characters they lack from FILES."""
    from pdfpoints.letterforms import stored_shapes
    kept: dict[str, dict[str, list[list[int]]]] = {}
    for font, char, numbers in stored_shapes():
        kept.setdefault(font, {}).setdefault(char, []).append([ord(char), *numbers])
    fonts = list(kept.items())
    files = {os.path.splitext(os.path.basename(p))[0]: D + p for p in FILES}
    fonts += [(n, from_file(os.path.join(D, p))) for n, p in BORROWED.items() if n not in kept and os.path.exists(os.path.join(D, p))]
    for n, chars in fonts:
        if n in files and os.path.exists(files[n]):
            for c, rs in from_file(files[n]).items():
                chars.setdefault(c, rs)
    return fonts


def main() -> None:
    if sys.argv[1:] == ["--add"]:
        write(added())
        return
    fonts = [(os.path.splitext(os.path.basename(p))[0], from_file(D + p)) for p in FILES if os.path.exists(D + p)]
    fonts += [(n, from_file(os.path.join(D, p))) for n, p in BORROWED.items() if os.path.exists(os.path.join(D, p))]
    named = from_pdfs(sys.argv[1:])
    # (a font whose map says "o" for a glyph with no hole is misnamed: a
    # letter's parts and holes must be the ones DejaVu Sans or Serif, or
    # Liberation Serif, has)
    refs = [{c: (len(r), sorted(v[3] for v in r)) for c, r in chars.items()} for n, chars in fonts
            if n in ("DejaVuSans", "DejaVuSerif", "LiberationSerif-Regular", "LiberationSerif-Italic")]
    for n in NAMED:
        chars = named.get(n, {})
        good = {c: r for c, r in chars.items() if any(ref.get(c) == (len(r), sorted(v[3] for v in r)) for ref in refs)}
        if len(good) >= 25 and len(good) >= 0.85 * len(chars):
            fonts.append((n, good))
        elif chars:
            print(f"{n} left out: {len(good)} of {len(chars)} letters as expected", file=sys.stderr)
    write(fonts)


NOTES = """\
The shapes of letters (letterforms.py), made by tests/make_letter_templates.py;
not to be edited.  A line "font NAME", then a line for each part of each of
the font's letters (an outer contour with its holes: "i" has two): the
letter; the part's number, how many parts the letter has, the part's holes;
the letter's advance (1/1000 em); the part's area (1/100000 of a square em)
and centre x, y (1/1000 em); its second moments xx, xy, yy and third moments
xxx, xxy, xyy, yyy (1/2000, free of size).
"""


def write(fonts: list[tuple[str, dict[str, list[list[int]]]]]) -> None:
    out = [NOTES]
    for n, chars in fonts:
        out.append(f"font {n}\n")
        out += [" ".join([c, *(str(v) for v in r[1:])]) + "\n" for c in sorted(chars) for r in chars[c]]
        print(f"{n}: {len(chars)}", file=sys.stderr)
    sys.stdout.buffer.write("".join(out).encode("utf-8"))


if __name__ == "__main__":
    main()
