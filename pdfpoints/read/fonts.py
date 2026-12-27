"""Fonts, as far as needed to read text and place glyphs.

pdfminer.six decodes strings with the font's encoding or CMap (including
CID fonts) and knows the ToUnicode maps and the metrics of the standard 14
fonts.  Glyph names in an encoding's /Differences array are mapped to
Unicode with the Adobe Glyph List as implemented by fontTools.  Codes of
CID fonts that no map explains are looked up in the embedded font program
(GlyphProgram: its cmap tables and glyph names), or told by the shapes of
their glyphs (font_shapes).  The ZapfDingbats marker
glyphs R's pdf() device draws are listed in producers/recorded.py.
"""

from __future__ import annotations

import io
import math
import re
from collections.abc import Iterable
from typing import Any

from pdfminer.cmapdb import CMap, CMapDB, FileCMap
from pdfminer.fontmetrics import FONT_METRICS
from pdfminer.pdftypes import PDFStream, resolve1
from pdfminer.psparser import literal_name

from ..letterforms import letters_of
from ..model import Box
from ..untrusted import tolerate
from .font_shapes import (
    CURVE_STEPS,
    T3_NUM,
    FontSpec,
    cid_outlines,
    controls,
    ligature_of,
    outline_ligature,
    outline_twin,
    shape_char,
    simple_tt_outlines,
    type3_shape_char,
)
from .glyphnames import in_glyph_list, to_unicode

# the built-in encoding of the standard Symbol font: its letters are Greek,
# and its upper half holds the mathematical signs (codes it shares with
# ASCII - digits, brackets, punctuation - mean the same and are left out)
_SYMBOL_GREEK = dict(zip("ABCDEFGHIKLMNOPQRSTUWXYZabcdefghijklmnopqrstuvwxyz",
                         "\u0391\u0392\u03a7\u0394\u0395\u03a6\u0393\u0397\u0399\u039a"
                         "\u039b\u039c\u039d\u039f\u03a0\u0398\u03a1\u03a3\u03a4\u03a5"
                         "\u03a9\u039e\u03a8\u0396"
                         "\u03b1\u03b2\u03c7\u03b4\u03b5\u03c6\u03b3\u03b7\u03b9\u03d5"
                         "\u03ba\u03bb\u03bc\u03bd\u03bf\u03c0\u03b8\u03c1\u03c3\u03c4"
                         "\u03c5\u03d6\u03c9\u03be\u03c8\u03b6"))
# matplotlib's own copy of TeX's symbol font (Cmsy10, a TrueType font of
# BaKoMa's) keeps TeX's codes 0 to 15 at 0xA1 on, and a PDF maps them to the
# Latin-1 characters there: \circ was "\u00b1" (220222_2-166)
_BAKOMA_SYMBOLS = {0xA1: "\u2212", 0xA2: "\u00b7", 0xA3: "\u00d7", 0xA7: "\u00b1", 0xB1: "\u00b0"}

SYMBOL_ENCODING: dict[int, str] = {
    **{ord(k): v for k, v in _SYMBOL_GREEK.items()},
    0x22: "\u2200", 0x24: "\u2203", 0x27: "\u220b", 0x2A: "\u2217", 0x2D: "\u2212",
    0x40: "\u2245", 0x4A: "\u03d1", 0x56: "\u03c2", 0x5C: "\u2234", 0x5E: "\u22a5",
    0x7E: "\u223c",
    0xA1: "\u03d2", 0xA2: "\u2032", 0xA3: "\u2264", 0xA4: "\u2044", 0xA5: "\u221e",
    0xA6: "\u0192", 0xAB: "\u2194", 0xAC: "\u2190", 0xAD: "\u2191", 0xAE: "\u2192",
    0xAF: "\u2193", 0xB0: "\u00b0", 0xB1: "\u00b1", 0xB2: "\u2033", 0xB3: "\u2265",
    0xB4: "\u00d7", 0xB5: "\u221d", 0xB6: "\u2202", 0xB7: "\u2022", 0xB8: "\u00f7",
    0xB9: "\u2260", 0xBA: "\u2261", 0xBB: "\u2248", 0xBC: "\u2026", 0xC5: "\u2295",
    0xC6: "\u2205", 0xC7: "\u2229", 0xC8: "\u222a", 0xD1: "\u2207", 0xD5: "\u220f",
    0xD6: "\u221a", 0xD7: "\u22c5", 0xD8: "\u00ac", 0xD9: "\u2227", 0xDA: "\u2228",
    0xE1: "\u2329", 0xE5: "\u2211", 0xF1: "\u232a", 0xF2: "\u222b",
}


_SYMBOL_GLYPHS = 97   # SymbolMT's glyphs 3 to 97 are its codes 32 to 126


# ligature glyphs are spelt out (fontTools maps "fi" to U+FB01)
_LIGATURES = str.maketrans({"\ufb00": "ff", "\ufb01": "fi", "\ufb02": "fl",
                            "\ufb03": "ffi", "\ufb04": "ffl", "\ufb05": "st", "\ufb06": "st"})


_CMAP_SECTION = re.compile(rb"begin(cidrange|cidchar)(.*?)end\1", re.DOTALL)
_CMAP_HEX = rb"<([0-9A-Fa-f\s]*)>"
_CMAP_RANGE = re.compile(_CMAP_HEX + rb"\s*" + _CMAP_HEX + rb"\s*(\d+)")
_CMAP_CHAR = re.compile(_CMAP_HEX + rb"\s*(\d+)")


def _embedded_cmap(font: Any, spec: FontSpec) -> None:
    """A Type 0 font whose /Encoding is an embedded CMap stream (PDFTron
    writes one-byte "Identity" CMaps this way): pdfminer looks CMaps up by
    name only and decodes such strings to nothing, so the codes -> CIDs of
    the stream's cidrange / cidchar sections (and a usecmap base) are read
    here."""
    cmap = getattr(font, "cmap", None)
    enc = resolve1(spec.get("Encoding"))
    if not isinstance(enc, PDFStream) or not isinstance(cmap, CMap) or cmap.code2cid:
        return
    try:
        data = enc.get_data()
    except Exception as fault:  # noqa: BLE001 - malformed PDF data can raise anything
        tolerate(fault, "read.fonts._embedded_cmap")
        return
    new = FileCMap()
    base = re.search(rb"/([^\s/<>\[\]()]+)\s+usecmap", data)
    if base:
        try:
            new.use_cmap(CMapDB.get_cmap(base.group(1).decode("latin-1")))
        except (CMapDB.CMapNotFound, AssertionError):
            pass
    def unhex(h: bytes) -> bytes:
        return bytes.fromhex(re.sub(rb"\s", b"", h).decode("ascii"))
    for kind, body in _CMAP_SECTION.findall(data):
        try:
            if kind == b"cidchar":
                for code, cid in _CMAP_CHAR.findall(body):
                    new.add_code2cid(unhex(code).decode("latin-1"), int(cid))
                continue
            for lo, hi, cid in _CMAP_RANGE.findall(body):
                lo, hi = unhex(lo), unhex(hi)
                if len(lo) != len(hi) or not lo or lo[:-1] != hi[:-1]:
                    continue
                for k in range(hi[-1] - lo[-1] + 1):
                    code = lo[:-1] + bytes([lo[-1] + k])
                    new.add_code2cid(code.decode("latin-1"), int(cid) + k)
        except ValueError:
            continue
    if not new.code2cid:
        return
    if re.search(rb"/WMode\s+1\b", data):
        new.set_attr("WMode", 1)
    font.cmap = new
    font.vertical = new.is_vertical()


_SHAPED_MAX = 600   # a font's glyphs looked at to tell its characters by shape: 600 at most (a subset's; 0586ace7de62: 24)
_RENUMBERED_SAME = 0.25  # a subset is renumbered when at most a quarter of its codes map to themselves


class FontInfo:
    """What the text reader needs of a font: character codes -> Unicode and
    glyph advance widths.  Wraps a pdfminer font and its font dictionary."""

    def __init__(self, font: Any, spec: FontSpec) -> None:
        self.font = font
        spec = resolve1(spec) if spec else {}
        spec = spec if isinstance(spec, dict) else {}
        self.base = str(getattr(font, "basefont", "") or "")
        # (/BaseFont an indirect object: pdfminer writes its reference,
        # "<PDFObjRef:22>" - the name is the object's (pdf-stress invariance
        # check, matplotlib pgf-pdflatex 5c7e952bbb73's font names changed
        # by qpdf, which numbers the objects anew)
        if self.base.startswith("<PDFObjRef"):
            v = resolve1(spec.get("BaseFont"))
            self.base = str(getattr(v, "name", None) or "") if v is not None else ""
        # the font's name without a subset prefix ("ABCDEF+DejaVuSans")
        name = self.base
        if not name:                      # Type 3 fonts (matplotlib): /BaseFont or /Name
            for key in ("BaseFont", "Name"):
                v = resolve1(spec.get(key))
                if v is not None:
                    name = getattr(v, "name", None) or str(v)
                    break
        self.name = name.split("+", 1)[1] if len(name) > 7 and name[6] == "+" else name
        # (Acrobat puts Adobe Pi Std, with ZapfDingbats' metrics, in the
        # place of ZapfDingbats: ArianeWuerbach-Phd-083's R points, black
        # and grey circles drawn as glyphs of AdobePiStd)
        self.dingbats = "dingbat" in self.base.lower() or "adobepistd" in self.base.lower()
        # (PSTricks' dot font: its glyphs are markers too, by glyph name -
        # producers.recorded.PSTRICKS_DOT_SYMBOLS)
        self.pstricks_dots = "pstricksdotfont" in self.base.lower()
        self.dingbats = self.dingbats or self.pstricks_dots
        # the standard Symbol font with its own encoding (no /Encoding):
        # R's pdf() writes "×", "−" and Greek letters in it (the ggplot2
        # styles page axis-sci: "2.5 × 10^-5" had read "2.5 ´ 10^-5")
        self.symbol = self.name == "Symbol" and resolve1(spec.get("Encoding")) is None
        _embedded_cmap(font, spec)
        self.two_byte = font.is_multibyte()
        self.diffs = _differences(spec)
        # /Widths of a simple font (Type 3 widths are in glyph space)
        self.widths = {}
        if not self.two_byte:
            first = resolve1(spec.get("FirstChar")) or 0
            for k, w in enumerate(resolve1(spec.get("Widths")) or []):
                w = resolve1(w)
                if isinstance(w, (int, float)):
                    self.widths[first + k] = w
        self.scale = getattr(font, "hscale", 0.001) * 1000.0
        self._em = _type3_em(spec, self.diffs)
        self._em_sure = False             # (its digits looked at: em)
        self.metrics = _standard_metrics(self.base) if not self.widths else None
        self._unicode_cache: dict[int, str] = {}
        self._pair_cache: dict[int, str] = {}      # (of two-byte codes: _pair_unicode)
        self._spec = spec
        self._program: GlyphProgram | None = None  # the font program, read when first needed
        self._program_read = False        # (whether it was looked for: None may mean none)
        self._shapes: dict[int, str] | None = None     # (_by_shape's answer)
        self.pairs = False                # two-byte strings read as one-byte (see decode)

    @property
    def em(self) -> float:
        """How many text space units the font's em is (_type3_em, or by
        its digits).  (Its digits looked at when its first text is shown:
        its codes are read once the page's fonts are all known.)"""
        if not self._em_sure:
            self._em_sure = True
            # (marker and bitmap fonts keep their size: 1)
            if self._em != 1.0:
                self._em = self._digits_em() or self._em
        return self._em

    def _digits_em(self) -> float | None:
        """The em of a Type 3 font drawn at its own size (a matrix of 1:
        cairo's copies of other Type 3 fonts), told by its digits' height;
        its /FontBBox is only as tall as the few glyphs it holds (stress-
        cairo-powers: digits alone, 5.8 for 10 pt, too small a "10" for
        its outlined exponent).  None for other fonts."""
        try:
            if getattr(resolve1(self._spec.get("Subtype")), "name", None) != "Type3" or not self.diffs:
                return None
            m = [float(resolve1(v)) for v in resolve1(self._spec.get("FontMatrix"))]
            d = math.hypot(m[2], m[3])
            if abs(d - 1.0) > _OWN_SIZE_TOL:
                return None
            procs = resolve1(self._spec.get("CharProcs")) or {}
            tall = []
            for code, name in self.diffs.items():
                st = resolve1(procs.get(name)) if self.unicode(code) in _DIGITS else None
                box = _D1_RE.match(st.get_data()) if isinstance(st, PDFStream) else None
                if box is not None:
                    tall.append(abs(float(box.group(2)) - float(box.group(1))) * d)
        except Exception as fault:  # noqa: BLE001 - malformed PDF data can raise anything
            tolerate(fault, "read.fonts.FontInfo._digits_em")
            return None
        return sorted(tall)[len(tall) // 2] / _DIGIT_EMS if tall and max(tall) > 0 else None

    def decode(self, data: bytes) -> list[tuple[float, str]]:
        """[(character code, Unicode text)] for the bytes of a string.

        A two-byte (Type 0) font that was taken for a one-byte one (no
        /Subtype, an unreadable descendant) shows its strings as byte pairs
        00 19 00 13: those are read as two-byte codes when the font
        program knows what they are."""
        if not self.two_byte and len(data) >= 2 and len(data) % 2 == 0 and \
                not any(data[0::2]) and any(data[1::2]):
            prog = self.program()
            if prog is not None and prog.two_byte:
                self.pairs = True
                return [((hi << 8) | lo, self._pair_unicode((hi << 8) | lo))
                        for hi, lo in zip(data[0::2], data[1::2])]
        return [(cid, self.unicode(cid)) for cid in self.font.decode(data)]

    def program(self) -> GlyphProgram | None:
        """The embedded font program's glyph names and Unicode map, or None."""
        if not self._program_read:
            self._program = GlyphProgram.load(self._spec)
            self._program_read = True
        return self._program

    def glyph_outline(self, code: int) -> list[list[tuple[float, float]]] | None:
        """The outline of a CID font's glyph (curves flattened), in
        1/1000 em from its origin, for a glyph that nothing names: no
        ToUnicode entry, no cmap table, no glyph names (wkhtmltopdf's Inter
        subsets once the ToUnicode map is gone - pdf-stress bundle of
        2026-12-16, seed 12, 0a974017c9aa).  The text reader draws such a
        glyph as a filled path, to be read by its shape as outlined text is
        (normalise.outlined_text).  None when the font program is not
        embedded or cannot be read, [] for a glyph with no outline."""
        if not self.two_byte:
            # (a Type 3 glyph: its procedure's path - pdftocairo's copies of
            # matplotlib's Type 3 fonts map every glyph to U+FFFD: pdf-stress
            # bundle of 2026-12-17, seed 14, f53a29eb9b63's labels lost)
            subtype = getattr(resolve1(self._spec.get("Subtype")), "name", None)
            if subtype == "TrueType":
                # (a simple TrueType font's glyph: its program's outline)
                if not hasattr(self, "_tt_outlines"):
                    self._tt_outlines = simple_tt_outlines(self._spec)
                tt = self._tt_outlines
                if tt is None:
                    return None
                gid = tt[1].get(code)
                return tt[0].get(gid, []) if gid is not None else []
            if self.diffs.get(code) is None or subtype != "Type3":
                return None
            return _type3_outline(self._spec, self.diffs[code])
        if not hasattr(self, "_cid_outlines"):
            self._cid_outlines = cid_outlines(self._spec)
        table = self._cid_outlines
        if table is None:
            return None
        gid = code if table[1] is None else table[1].get(code)
        return table[0].get(gid, []) if gid is not None else []

    def _pair_unicode(self, code: int) -> str:
        u = self._pair_cache.get(code)
        if u is None:
            prog = self.program()
            u = self._pair_cache[code] = _printable(prog.unicode(code) if prog else "")
        return u

    def unicode(self, cid: int) -> str:
        u = self._unicode_cache.get(cid)
        if u is None:
            u = _printable(self._lookup(cid).translate(_LIGATURES))
            if u == "\ufffd":
                u = self._by_shape().get(cid, u)
            self._unicode_cache[cid] = u
        return u

    def _by_shape(self) -> dict[int, str]:
        """{code: character} for a font whose map is lost, by its glyphs'
        outlines (letterforms.letters_of): the codes no map names."""
        if self._shapes is None:
            codes: Iterable[int] = ()
            if self.two_byte:
                self.glyph_outline(0)           # (loads the program's outlines)
                table = self._cid_outlines
                if table is not None:
                    codes = table[1] if table[1] is not None else table[0]
            else:
                codes = self.diffs
            glyphs: dict[int, list[list[tuple[float, float]]]] = {}
            blank: dict[int, str] = {}
            for c in list(codes)[:_SHAPED_MAX]:
                polys = self.glyph_outline(c)
                if polys:
                    glyphs[c] = polys
                elif polys is not None:
                    blank[c] = " "          # (a glyph that draws nothing)
            known = letters_of(glyphs, 1000.0)
            self._shapes = {**blank, **known} if known else {}
        return self._shapes

    def _lookup(self, c: int) -> str:
        """Unicode for one character code: the ToUnicode map, then glyph
        names of /Differences (Adobe Glyph List), then fixes for TeX symbol
        fonts and dashes, then the font's base encoding."""
        if self.two_byte and c in _BAKOMA_SYMBOLS and "CMSY10" in self.base.upper():
            return _BAKOMA_SYMBOLS[c]
        umap = getattr(self.font, "unicode_map", None)
        if umap is not None:
            try:
                u = umap.get_unichr(c)
            except KeyError:
                pass
            else:
                if u.isspace() and self._blank_map(umap) and self.glyph_outline(c):
                    # (what the font's encoding says, a CID font's program,
                    # or its glyph's shape)
                    if not self.two_byte:
                        return getattr(self.font, "cid2unicode", {}).get(c) or chr(c)
                    prog = self.program()
                    return (prog.unicode(c) if prog is not None else "") or "\ufffd"
                if c in self.diffs and self._stale_map(umap):
                    named = to_unicode(self.diffs[c])
                    if named and not controls(named):
                        return named
                return self._checked(c, u, umap)
        if c in self.diffs and (lig := _pk_ligature(self._spec, self.diffs[c], c)) is not None:
            return lig
        if c in self.diffs:
            u = to_unicode(self.diffs[c])
            if u and not controls(u):
                return u
            # a name that is no character name: "uni00000013" spells glyph
            # number 0x13 (Type 3 copies of TrueType fonts), which the Adobe
            # Glyph List reads as U+0000 U+0013.  The code keeps its
            # standard meaning then (48 is "0").
            # codes renumbered from 0 (2407.03385v3's matplotlib Type 3
            # fonts: code 0 is "uni00000011", code 32 "uni0000005b"): the
            # glyph number read in the Macintosh standard glyph order, which
            # TrueType fonts keep for the printable ASCII characters (glyph
            # 3 the space, 19 "0", 36 "A": the character 29 on)
            # (glyph numbers of Windows' Symbol font, "g68", in the order of
            # its codes: 68 the alpha, 32 "=" - cheyette2024limited-006's
            # "\u03b1 = 0.15")
            m = re.fullmatch(r"g(\d+)", self.diffs[c])
            if m and self.base.split("+")[-1] == "SymbolMT" and 3 <= (g := int(m.group(1))) <= _SYMBOL_GLYPHS:
                return SYMBOL_ENCODING.get(g + 29) or chr(g + 29)
            m = re.fullmatch(r"uni([0-9A-Fa-f]{8})", self.diffs[c])
            if m and self._renumbered_glyphs() and 3 <= int(m.group(1), 16) <= 97:
                return chr(int(m.group(1), 16) + 29)
            if m and self._renumbered_glyphs() and _type3_bar(self._spec, self.diffs[c]):
                # beyond the ASCII glyphs: a lone bar about the middle is
                # the minus sign (no.ntnu_inspera_146721987_149459097-037's
                # glyph 0xED: "-30" ... "-10" read "?30" and the y axis
                # had no negative labels)
                return "\u2212"
            if 0x20 <= c < 0x7F:
                return chr(c)
            if not u:
                # a made-up name ("s4": PostScript copies of TrueType
                # subsets): the glyph is known by its outline
                return outline_twin(self._spec, self.base, self.diffs[c]) or \
                    outline_ligature(self._spec, self.diffs[c]) or "?"
        if "CMSY" in self.base.upper() and c in (0, 0xA1):
            return "-"                       # TeX's minus sign
        if c in (0x96, 0x97, 0xAD):
            return "-"                       # en dash, em dash, soft hyphen
        if not self.two_byte and self.symbol:
            u = SYMBOL_ENCODING.get(c)
            if u:
                return u
        if not self.two_byte:
            name = self._builtin_names().get(c)
            if name:
                u = to_unicode(name.split(".")[0])
                if u and not controls(u):
                    return u
            u = getattr(self.font, "cid2unicode", {}).get(c)
            if isinstance(u, str) and u and not controls(u):
                return u
        # no map to Unicode in the PDF: the font program's own (its cmap
        # table, or its glyph names: "zero", "uni0036")
        if self.two_byte:                    # (codes of one-byte fonts are no glyph ids)
            prog = self.program()
            if prog is not None:
                u = prog.unicode(c)
                if u:
                    return u
            elif "Identity" in self._ordering():
                # glyph numbers of a font that is not embedded: nothing
                # tells which characters they are
                return "\ufffd"
        return chr(c) if 0 <= c < 0x110000 else "?"

    def _builtin_names(self) -> dict[int, str]:
        """{code: glyph name} of the encoding built into an embedded CFF
        program (FontFile3/Type1C) of a simple font whose dictionary names
        no /Encoding: such a font's codes mean what its program says, not
        the standard encoding's (pdfminer reads the built-in encoding of
        Type 1 programs only).  SoftwareCostEstMetricsManualDefenseSystems-
        103's pgfplots tick labels in TeX's math italic CMMI: code 58 is
        "period" there, not ":" ("0.5" read "0:5").  {} otherwise."""
        if not hasattr(self, "_builtin"):
            self._builtin: dict[int, str] = {}
            if "Encoding" not in self._spec and not self.two_byte:
                try:
                    fd = resolve1(self._spec.get("FontDescriptor")) or {}
                    st = resolve1(fd.get("FontFile3"))
                    if isinstance(st, PDFStream) and literal_name(resolve1(st.get("Subtype"))) == "Type1C":
                        from fontTools.cffLib import CFFFontSet
                        cff = CFFFontSet()
                        cff.decompile(io.BytesIO(st.get_data()), None)
                        enc = getattr(cff[cff.fontNames[0]], "Encoding", None)
                        if isinstance(enc, list):
                            self._builtin = {k: n for k, n in enumerate(enc) if n and n != ".notdef"}
                except Exception as fault:  # noqa: BLE001 - a broken font program: no help from it
                    tolerate(fault, "read.fonts.FontInfo._builtin_names")
                    self._builtin = {}
        return self._builtin

    def _renumbered_glyphs(self) -> bool:
        """Do glyph-number names ("uni00000013") stand at codes below the
        space - codes given out afresh, not the characters' own?"""
        if not hasattr(self, "_renum_glyphs"):
            self._renum_glyphs = any(k < 0x20 and re.fullmatch(r"uni[0-9A-Fa-f]{4}(?:[0-9A-Fa-f]{4})?", v)
                                     for k, v in self.diffs.items())
        return self._renum_glyphs

    def _ordering(self) -> str:
        """The CIDSystemInfo ordering of a Type 0 font ('' if none)."""
        try:
            df = resolve1(resolve1(self._spec.get("DescendantFonts"))[0])
            info = resolve1(df.get("CIDSystemInfo")) or {}
            o = resolve1(info.get("Ordering"))
            return o.decode("latin1") if isinstance(o, bytes) else str(o or "")
        except Exception as fault:  # noqa: BLE001 - malformed PDF data can raise anything
            tolerate(fault, "read.fonts.FontInfo._ordering")
            return ""

    def _checked(self, c: int, u: str, umap: Any) -> str:
        """A ToUnicode entry, repaired where a producer that could not name a
        glyph mapped its code to itself (Office for Mac via Quartz: a
        Calibri subset renumbered from 0x21 maps the space, code 0x24, to
        "$" and the "ti" ligature, code 0x38, to "8").  Such an entry is
        suspect in a renumbered subset (most codes map elsewhere): it is a
        space if its glyph has no outline, and a lost ligature if another
        code of a different width already maps to that character."""
        # white space by a control code (wkhtmltopdf: QtWebKit sets the
        # tabs around matplotlib's superscript <tspan> in a fallback font
        # whose only glyph maps to U+0009; dropped as a control, the tab
        # was an empty label between "10", "−" and "8" of 10^-8)
        if u and all(ch in "\t\n\r\f\v" for ch in u):
            return " "
        # a space in the ToUnicode map that the embedded TrueType program
        # gives a visible character (2020.01.30.927558.full-023 and -026:
        # Word's Arial subset maps glyph 0xEE, its "multiply", to U+0020 as
        # well as glyph 3; "ε=|Δ|×n" read "ε=|Δ| n")
        if u == " " and self.two_byte:
            prog = self.program()
            pu = _printable(prog.unicode(c)) if prog is not None else ""
            # (not a private-use code: 61676858-74's program calls its
            # space U+F007)
            if pu and pu.strip() and not any(0xE000 <= ord(ch) <= 0xF8FF for ch in pu):
                return pu
        # a private-use code in the ToUnicode map for a glyph the embedded
        # program knows as a character (the user's matplotlib-pgfxelatex-
        # sigdigits: an Inter subset maps its "+" to U+EE47, and the offset
        # "+1e6" read as no number)
        if u and all(0xE000 <= ord(ch) <= 0xF8FF for ch in u):
            prog = self.program()
            pu = _printable(prog.unicode(c)) if prog is not None else ""
            if pu and pu.strip() and not any(0xE000 <= ord(ch) <= 0xF8FF for ch in pu):
                return pu
            # (or known by its shape, its program naming no glyphs: XeTeX's
            # CID-keyed Inter subset of matplotlib's pgf output)
            if self.two_byte:
                sh = shape_char(self._spec, c)
            elif c in self.diffs:
                sh = type3_shape_char(self._spec, self.diffs[c])
            else:
                sh = ""
            if sh:
                return sh
        if u != chr(c) or self.two_byte or not self._renumbered(umap):
            return u
        glyphs = self._simple_glyphs()
        if glyphs is None:
            return u
        g = glyphs.get(c)
        if g is not None and g["contours"] == 0 and g["advance"] > 0:
            return " "
        twins = [k for k, v in umap.cid2unichr.items() if v == u and k != c]
        if not twins or all(abs(self.widths.get(k, 0) - self.widths.get(c, 0)) < 1 for k in twins):
            return u
        return ligature_of(c, glyphs, umap) or "\ufffd"

    def _blank_map(self, umap: Any) -> bool:
        """Does the ToUnicode map call every glyph a space, two or more of
        them (1-s2.0-S1877050923012188-main-002: the Calibri of Word's
        charts as a journal's typesetters wrote it, digits and all)?"""
        if not hasattr(self, "_blank"):
            said = set(getattr(umap, "cid2unichr", {}).values())
            self._blank = said == {" "} and len(umap.cid2unichr) >= 2
        return self._blank

    def _stale_map(self, umap: Any) -> bool:
        """Is the ToUnicode map of a Type 3 font written for other codes
        than the font's: half its codes or more past the font's last one?
        Ghostscript renumbers the glyphs of matplotlib's Type 3 fonts from 0
        and keeps the old map (pdf-stress seed 20's 65f287f0298a: code 0,
        /uniFB00, mapped to the mu of the old code 0)."""
        if not hasattr(self, "_stale"):
            last = resolve1(self._spec.get("LastChar"))
            codes = list(getattr(umap, "cid2unichr", {}))
            self._stale = getattr(resolve1(self._spec.get("Subtype")), "name", None) == "Type3" and \
                isinstance(last, int) and len(codes) >= _STALE_MIN and \
                sum(1 for k in codes if k > last) >= _STALE_FRAC * len(codes)
        return self._stale

    def _renumbered(self, umap: Any) -> bool:
        if not hasattr(self, "_renum"):
            m = umap.cid2unichr
            same = sum(1 for k, v in m.items() if v == chr(k))
            # (a subset font, its codes given out afresh from 0x21)
            self._renum = len(self.base) > 7 and self.base[6] == "+" and len(m) >= 8 and same <= _RENUMBERED_SAME * len(m)
        return self._renum

    def _simple_glyphs(self) -> dict[int, dict[str, Any]] | None:
        if not hasattr(self, "_glyphs"):
            self._glyphs = _simple_glyph_metrics(self._spec)
        return self._glyphs

    def width(self, code: int, u: str) -> float:
        """Advance width of a glyph in 1/1000 em."""
        if self.two_byte:                    # CID fonts: /W and /DW (pdfminer)
            return float(self.font.char_width(code)) * 1000.0
        if self.pairs:                       # byte pairs: the descendant's /W
            prog = self.program()
            return prog.width(code) if prog else 500.0
        w = self.widths.get(code)
        if w is not None:
            return float(w) * self.scale
        if self.metrics:                     # standard 14 font without /Widths
            w = self.metrics.get(u)
            if w is not None:
                return float(w)
        return float(_HELVETICA.get(u, 556))


def _printable(u: str) -> str:
    """Text without control characters (codes no map explains come out as
    them: they are dropped, so that an unreadable label is no label)."""
    if u and controls(u):
        return "".join(ch for ch in u if not (ord(ch) < 0x20 or 0x7F <= ord(ch) < 0xA0))
    return u


class GlyphProgram:
    """What an embedded font program says about its glyphs: character code
    -> glyph (through /CIDToGIDMap for CID fonts) -> Unicode, from the
    program's cmap table (reversed) or its glyph names (Adobe Glyph List).
    For PDFs that give no ToUnicode map and whose codes pdfminer cannot
    explain.  TrueType and OpenType (FontFile2, FontFile3/OpenType) and bare
    CFF (FontFile3/Type1C, CIDFontType0C) programs are read."""

    def __init__(self, gid_unicode: dict[int, str], cid_to_gid: dict[int, int] | None, two_byte: bool, widths: dict[int, float], dw: int) -> None:
        self.gid_unicode = gid_unicode
        self.cid_to_gid = cid_to_gid       # None = identity
        self.two_byte = two_byte
        self.widths = widths
        self.dw = dw

    def unicode(self, code: int) -> str:
        gid = code if self.cid_to_gid is None else self.cid_to_gid.get(code)
        return self.gid_unicode.get(gid, "") if gid is not None else ""

    def width(self, code: int) -> float:
        return float(self.widths.get(code, self.dw))

    @staticmethod
    def load(spec: FontSpec) -> GlyphProgram | None:
        try:
            return GlyphProgram._load(spec)
        except Exception as fault:  # noqa: BLE001 - a broken font program: no help from it
            tolerate(fault, "read.fonts.GlyphProgram.load")
            return None

    @staticmethod
    def _load(spec: FontSpec) -> GlyphProgram | None:
        spec = resolve1(spec) if spec else {}
        if not isinstance(spec, dict):
            return None
        two_byte = False
        desc_font = spec
        dfs = resolve1(spec.get("DescendantFonts"))
        if dfs:
            desc_font = resolve1(dfs[0]) or {}
            two_byte = True
        sub = literal_name(resolve1(desc_font.get("Subtype"))) if desc_font.get("Subtype") else ""
        if sub in ("CIDFontType0", "CIDFontType2"):
            two_byte = True
        fd = resolve1(desc_font.get("FontDescriptor")) or {}
        data = kind = None
        for key in ("FontFile2", "FontFile3", "FontFile"):
            st = resolve1(fd.get(key))
            if isinstance(st, PDFStream):
                data, kind = st.get_data(), key
                if key == "FontFile3":
                    kind = literal_name(resolve1(st.get("Subtype"))) if st.get("Subtype") else "Type1C"
                break
        if data is None or kind is None or kind == "FontFile":    # (Type 1 programs: not read)
            return None
        gid_unicode = _program_unicode(data, kind)
        if not gid_unicode:
            return None
        # CID -> glyph
        cid_to_gid = None
        m = resolve1(desc_font.get("CIDToGIDMap"))
        if isinstance(m, PDFStream):
            raw = m.get_data()
            cid_to_gid = {k // 2: (raw[k] << 8) | raw[k + 1] for k in range(0, len(raw) - 1, 2)}
        widths, dw = {}, resolve1(desc_font.get("DW")) or 1000
        w = resolve1(desc_font.get("W")) or []
        k = 0
        while k < len(w):
            first = resolve1(w[k])
            nxt = resolve1(w[k + 1]) if k + 1 < len(w) else None
            if isinstance(nxt, list):
                for j, v in enumerate(nxt):
                    widths[first + j] = resolve1(v)
                k += 2
            elif k + 2 < len(w):
                for c in range(first, resolve1(nxt) + 1):
                    widths[c] = resolve1(w[k + 2])
                k += 3
            else:
                break
        return GlyphProgram(gid_unicode, cid_to_gid, two_byte, widths, dw)


def _program_unicode(data: bytes, kind: str) -> dict[int, str]:
    """{glyph id: Unicode text} of a font program."""
    out = {}
    names = []
    if kind in ("Type1C", "CIDFontType0C"):
        from fontTools.cffLib import CFFFontSet
        cff = CFFFontSet()
        cff.decompile(io.BytesIO(data), None)
        top = cff[cff.fontNames[0]]
        names = top.getGlyphOrder()
        mac = _mac_order_cids(top, names)
        if mac:
            return mac
    else:
        from fontTools.ttLib import TTFont
        tt = TTFont(io.BytesIO(data), lazy=True)
        names = tt.getGlyphOrder()
        index = {n: g for g, n in enumerate(names)}
        if "cmap" in tt:
            for table in tt["cmap"].tables:
                if not table.isUnicode():
                    continue
                for cp, name in sorted(table.cmap.items(), reverse=True):
                    g = index.get(name)
                    if g is not None and cp >= 0x20:
                        out[g] = chr(cp)       # (the smallest code point wins)
    for g, name in enumerate(names):
        if g not in out and name and not name.startswith((".", "glyph", "cid")):
            u = to_unicode(name.split(".")[0])  # "zero.numr" -> "0"
            if u and all(ord(ch) >= 0x20 for ch in u):
                out[g] = u
    return out


_DIGITS_MIN = 3             # a font's digits checked with 3 or more
_DIGITS_SAME_HEIGHT = 1.06  # digits of one height within 6%
_PERIOD_MAX_H = 0.3         # a full stop at most 0.3 of the digits' height
_PERIOD_MAX_BASE = 0.1      # sitting within 0.1 of it of the baseline


def _mac_order_cids(top: Any, names: list[str]) -> dict[int, str]:
    """{CID: Unicode text} of a CID-keyed CFF program converted from a
    TrueType font whose glyphs keep their TrueType numbers as CIDs, in the
    Macintosh standard order of the first 258 glyphs (ArianeWuerbach-Phd-219:
    R's Arial, "BEJGKK+Arial" with CIDs 3 = space, 17 = period, 19 ... 28 =
    the digits, 36 = A, 68 = a, and no glyph names or ToUnicode map), or
    {}.  Only when every name is a CID ("cid00019") and the shapes agree
    with that order: CID 3, if present, blank; three or more digit CIDs
    (19 ... 28) present, all of one height (within 6%: round digits
    overshoot the baseline, 707 ... 731 units) and taller than
    wide; a period (17), if present, small and on the baseline."""
    import re

    from fontTools.pens.boundsPen import BoundsPen
    from fontTools.ttLib.standardGlyphOrder import standardGlyphOrder
    cids = {}
    for name in names:
        if name == ".notdef":
            continue
        m = re.fullmatch(r"cid(\d+)", name)
        if not m:
            return {}
        cids[int(m.group(1))] = name
    cs = top.CharStrings

    def bounds(cid: int) -> Box | None:
        pen = BoundsPen(None)
        cs[cids[cid]].draw(pen)
        got: Box | None = pen.bounds
        return got
    digits = [c for c in range(19, 29) if c in cids]
    if len(digits) < _DIGITS_MIN:
        return {}
    found = [bounds(c) for c in digits]
    bs = [b for b in found if b is not None]
    if len(bs) < len(found):
        return {}
    hs = [b[3] - b[1] for b in bs]
    if max(hs) > _DIGITS_SAME_HEIGHT * min(hs) or any(b[3] - b[1] <= b[2] - b[0] for b in bs):
        return {}
    if 3 in cids and bounds(3) is not None:
        return {}
    if 17 in cids:
        b = bounds(17)
        if b is None or b[3] - b[1] > _PERIOD_MAX_H * max(hs) or b[1] > _PERIOD_MAX_BASE * max(hs):
            return {}
    out = {}
    for cid in cids:
        if cid < len(standardGlyphOrder):
            u = to_unicode(standardGlyphOrder[cid])
            if u and all(ord(ch) >= 0x20 for ch in u):
                out[cid] = u
    return out


# TeX's ligatures in its text fonts: Cork (T1) codes 27 to 31, the
# original (OT1) 11 to 15 - ff, fi, fl, ffi, ffl
_TEX_LIGATURES = {27: "ff", 28: "fi", 29: "fl", 30: "ffi", 31: "ffl",
                  11: "ff", 12: "fi", 13: "fl", 14: "ffi", 15: "ffl"}


def _pk_ligature(spec: FontSpec, name: Any, c: int) -> str | None:
    """The ligature a dvips bitmap (PK) font's glyph "aNN" at code NN draws
    (a Type 3 font),
    where NN is one of TeX's ligature codes, as its letters; else None.
    dvips names each glyph by its code, so "a28" is no dingbat but the T1
    font's "fi" (pdf-stress bundle of 2026-12-16, seed 11, 55e5155da0cc:
    pgfplots' turned names "Configuration ..." read "Con?guration")."""
    if not (isinstance(name, str) and name == f"a{c}" and c in _TEX_LIGATURES):
        return None
    return _TEX_LIGATURES[c] if getattr(resolve1(spec.get("Subtype")), "name", None) == "Type3" else None


def _type3_outline(spec: FontSpec, name: Any) -> list[list[tuple[float, float]]] | None:
    """The filled outline Type 3 glyph `name`'s procedure draws (m, l, c,
    v, y, re and h, in q ... Q; curves flattened), through the font's
    matrix, in 1/1000 em from its origin (FontInfo.glyph_outline); None
    when the procedure does more than fill one path (strokes, images,
    colours, other operators)."""
    try:
        procs = resolve1(spec.get("CharProcs")) or {}
        st = resolve1(procs.get(name))
        if not isinstance(st, PDFStream):
            return None
        m = [float(resolve1(v)) for v in resolve1(spec.get("FontMatrix"))]
        data = st.get_data()
        d = re.search(rb"(?<![A-Za-z])d[01](?![A-Za-z])", data)
        toks = re.findall(rb"(" + T3_NUM + rb")|([A-Za-z*]+)", data[d.end() if d else 0:])
    except Exception as fault:  # noqa: BLE001 - malformed PDF data can raise anything
        tolerate(fault, "read.fonts._type3_outline")
        return None

    def put(x: float, y: float) -> tuple[float, float]:
        return ((m[0] * x + m[2] * y + m[4]) * 1000.0, (m[1] * x + m[3] * y + m[5]) * 1000.0)

    subs: list[list[tuple[float, float]]] = []
    nums: list[float] = []
    cur = (0.0, 0.0)
    filled = False
    for num, op in toks:
        if num:
            nums.append(float(num))
            continue
        if op == b"m" and len(nums) == 2:
            cur = (nums[0], nums[1])
            subs.append([put(*cur)])
        elif op == b"l" and len(nums) == 2 and subs:
            cur = (nums[0], nums[1])
            subs[-1].append(put(*cur))
        elif op in (b"c", b"v", b"y") and len(nums) in (4, 6) and subs:
            if op == b"c":
                p1, p2, p3 = (nums[0], nums[1]), (nums[2], nums[3]), (nums[4], nums[5])
            elif op == b"v":
                p1, p2, p3 = cur, (nums[0], nums[1]), (nums[2], nums[3])
            else:
                p1, p2, p3 = (nums[0], nums[1]), (nums[2], nums[3]), (nums[2], nums[3])
            p0 = cur
            for i in range(1, CURVE_STEPS + 1):
                t = i / CURVE_STEPS
                u = 1 - t
                subs[-1].append(put(u * u * u * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t * t * t * p3[0],
                                    u * u * u * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t * t * t * p3[1]))
            cur = p3
        elif op == b"re" and len(nums) == 4:
            x, y, w, h = nums
            subs.append([put(x, y), put(x + w, y), put(x + w, y + h), put(x, y + h)])
        elif op in (b"f", b"f*", b"F"):
            filled = True
        elif op not in (b"h", b"q", b"Q", b"n") or nums:
            return None
        nums = []
    # (a procedure that draws nothing at all is a space's: [])
    return [sp for sp in subs if len(sp) > 2] if filled or not subs else None


def _simple_glyph_metrics(spec: FontSpec) -> dict[int, dict[str, Any]] | None:
    """{code: {"contours", "advance", "xmin", "ymin", "xmax", "ymax",
    "upem"}} of a simple TrueType font's embedded program (codes through
    its (1, 0) or (3, 0) cmap), or None."""
    try:
        from fontTools.ttLib import TTFont
        fd = resolve1(spec.get("FontDescriptor")) or {}
        st = resolve1(fd.get("FontFile2"))
        if not isinstance(st, PDFStream):
            return None
        tt = TTFont(io.BytesIO(st.get_data()))
        cmap: dict[int, str] = {}
        for t in tt["cmap"].tables:
            if (t.platformID, t.platEncID) in ((1, 0), (3, 0)):
                for code, name in t.cmap.items():
                    cmap.setdefault(code & 0xFF, name)    # (symbol cmaps: 0xF000 + code)
        glyf, hmtx, upem = tt["glyf"], tt["hmtx"], tt["head"].unitsPerEm
        out = {}
        for code, name in cmap.items():
            gl = glyf[name]
            n = gl.numberOfContours
            if n != 0:
                gl.recalcBounds(glyf)
            out[code] = {"contours": n, "advance": hmtx[name][0], "upem": upem,
                         "xmin": getattr(gl, "xMin", 0), "ymin": getattr(gl, "yMin", 0),
                         "xmax": getattr(gl, "xMax", 0), "ymax": getattr(gl, "yMax", 0)}
        return out
    except Exception as fault:  # noqa: BLE001 - no program, or one fontTools cannot read
        tolerate(fault, "read.fonts._simple_glyph_metrics")
        return None


_MINUS_BAR_LENGTHS = 3   # a Type 3 minus bar is 3 times as wide as tall
_MINUS_BAR_LO_EM = 0.15  # from 0.15 em
_MINUS_BAR_HI_EM = 0.6   # to 0.6 em above the baseline


def _type3_bar(spec: FontSpec, name: Any) -> Any:
    """Is Type 3 glyph `name` a single filled bar about the middle of the em:
    its box (from d0/d1) at least 3 times as wide as tall, between 0.15 and
    0.6 em above the baseline, and its outline one rectangle (one m, then
    lines only)?  (The em: 1000 glyph units through a 0.001 matrix.)"""
    try:
        procs = resolve1(spec.get("CharProcs")) or {}
        st = resolve1(procs.get(name))
        if not isinstance(st, PDFStream):
            return False
        data = st.get_data()
        d1 = re.search(rb"([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+d1", data)
        if d1 is None:
            return False
        x0, y0, x1, y1 = (float(v) for v in d1.groups()[2:])
        body = data[d1.end():]
        if len(re.findall(rb"(?<![A-Za-z])[mcvyre](?![A-Za-z])", body)) != 1 or \
                not re.search(rb"(?<![A-Za-z])m(?![A-Za-z])", body) or \
                len(re.findall(rb"(?<![A-Za-z])l(?![A-Za-z])", body)) not in (3, 4):
            return False
        m = [float(resolve1(v)) for v in resolve1(spec.get("FontMatrix"))]
        em = 1.0 / math.hypot(m[2], m[3]) if math.hypot(m[2], m[3]) > 0 else 1000.0
        w, h = x1 - x0, y1 - y0
        return h > 0 and w >= _MINUS_BAR_LENGTHS * h and _MINUS_BAR_LO_EM * em <= y0 and y1 <= _MINUS_BAR_HI_EM * em
    except (TypeError, ValueError, IndexError, AttributeError):
        return False


_MATRIX_LO = 0.0009  # a matrix scaling by about 0.001 (1000 units to the em)
_MATRIX_HI = 0.0011  # (the largest such scale)
_TT_UNITS = 2048.0   # a TrueType font's units to the em
_TT_TENTH = 10.0     # a matrix of 10 / 2048, Ghostscript's Type 3 copies (0.004883)
_TT_OFF = 0.001      # within a thousandth (0.00002)
_OWN_SIZE_TOL = 0.01   # stress-cairo-powers: a Type 3 matrix of 1 within 1%
_DIGIT_EMS = 0.72      # digits are 0.72 em tall (DejaVu Sans 0.74, Helvetica 0.71)
_DIGITS = frozenset("0123456789")
_D1_RE = re.compile(rb"\s*\S+\s+\S+\s+\S+\s+(\S+)\s+\S+\s+(\S+)\s+d1\b")
_BBOX_EMS = 1.3      # a font's box is taken for 1.3 em tall


def _type3_em(spec: FontSpec, diffs: dict[int, str]) -> float:
    """How many text space units a Type 3 font's em is: its glyph space
    has no em, so its /FontBBox height is taken for 1.3 em (most fonts'
    boxes are 1.2 to 1.4 em tall), through its /FontMatrix.  2407.03385v3's
    matplotlib Type 3 fonts, 2 048 units to the em and a matrix of
    0.004883, set 8 pt labels at /Tf 0.82: taken for 0.8 pt, they were no
    labels.  1 for other fonts, for a Type 3 font whose matrix scales by
    0.001, and for one whose glyphs are not all named by glyph number or
    by Adobe Glyph List names (marker glyphs - short-years's font "A",
    glyphs a0, a1 ... - keep their size).  no.ntnu_inspera_146721987_
    149459097-040's matplotlib labels (glyphs zero, one, A ..., a matrix of
    0.004883) were 0.6 pt and read as no labels; zheng-phd-143's labels,
    glyphs named by their codes (s97 ...), 0.7 pt (_code_named).  Nor for
    one whose glyphs advance by over 1.5 em each, whatever their names: no
    font's do (cairo's copies of matplotlib's PostScript fonts, a matrix
    of 1 and glyphs 6 units wide at /Tf 1 - pdf-stress seed 20's
    a5e6c4aaf583, its labels 0.4 pt)."""
    try:
        if getattr(resolve1(spec.get("Subtype")), "name", None) != "Type3" or not diffs:
            return 1.0
        if not _wide_advances(spec) and not all(re.fullmatch(r"uni[0-9A-Fa-f]{4}(?:[0-9A-Fa-f]{4})?", v) or in_glyph_list(v) or v in _LIGATURE_NAMES or _code_named(k, v)
                        for k, v in diffs.items()):
            return 1.0                    # (only copies of TrueType text fonts)
        m = [float(resolve1(v)) for v in resolve1(spec.get("FontMatrix"))]
        d = math.hypot(m[2], m[3])
        if _MATRIX_LO <= d <= _MATRIX_HI:
            return 1.0                    # (1 000 units to the em, as in other fonts)
        # (TrueType's 2 048 units to the em at a tenth of the size, told by
        # the matrix: DejaVu Sans's box is 1.7 em - pdf-stress seed 18's
        # da05971e2e5b, 6.9 pt numbers taken for 9.0, set 0.6 pt too high)
        em = d * _TT_UNITS
        if abs(em - _TT_TENTH) <= _TT_OFF * _TT_TENTH:
            return em
        bb = [float(resolve1(v)) for v in resolve1(spec.get("FontBBox"))]
        h = abs(bb[3] - bb[1]) * d
        return h / _BBOX_EMS if h > 0 else 1.0
    except (TypeError, ValueError, IndexError):
        return 1.0


_WIDE_ADVANCE_EMS = 1.5  # pdf-stress seed 20, a5e6c4aaf583: glyphs advancing over 1.5 em (6.4), five or more
_WIDE_GLYPHS_MIN = 5


def _wide_advances(spec: FontSpec) -> bool:
    """Is a Type 3 font's median advance width over 1.5 of what a size of 1
    would make its em?  Of fonts whose characters are given only
    (short-years' dvips-like bitmap fonts, a0, a1 ..., are drawn at their
    size; their marks stay no words)."""
    if "ToUnicode" not in spec:
        return False
    ws = sorted(float(resolve1(w)) for w in resolve1(spec.get("Widths")) or [] if float(resolve1(w)) > 0)
    m = [float(resolve1(v)) for v in resolve1(spec.get("FontMatrix"))]
    return len(ws) >= _WIDE_GLYPHS_MIN and ws[len(ws) // 2] * math.hypot(m[0], m[1]) > _WIDE_ADVANCE_EMS


_LIGATURE_NAMES = frozenset({"ff", "fi", "fl", "ffi", "ffl"})   # (not in the parser's Adobe Glyph List)
_STALE_MIN = 4      # a ToUnicode map judged stale by 4 codes or more
_STALE_FRAC = 0.5   # half of them past the font's last code (pdf-stress seed 20, 65f287f0298a: 23 of 27)
_CODE_NAMED_MIN = 32   # glyphs named by their own code: printable codes only (zheng-phd-143)


def _code_named(code: int, name: str) -> bool:
    """A glyph named "s" and its own code ("s97" at code 97): Origin's
    Type 3 copies of text fonts (zheng-phd-143's labels, 2 048 units to
    the em); a marker font's "a0", "a1" ... are named otherwise."""
    return code >= _CODE_NAMED_MIN and name == f"s{code}"


def _differences(spec: FontSpec) -> dict[int, str]:
    """{code: glyph name} from the /Differences of the font's encoding."""
    enc = resolve1(spec.get("Encoding"))
    out = {}
    if isinstance(enc, dict):
        code = 0
        for item in resolve1(enc.get("Differences")) or []:
            item = resolve1(item)
            if isinstance(item, int):
                code = item
            else:
                out[code] = literal_name(item) if not isinstance(item, str) else item
                code += 1
    return out


def _standard_metrics(base: str) -> dict[str, Any] | None:
    """Glyph widths (by character) of a standard font that a PDF uses
    without a /Widths array, recognised also under the usual alias names
    (Arial, TimesNewRoman, ...); None if unknown."""
    name = base.split("+", 1)[-1]                 # drop subset prefix ABCDEF+
    n = name.replace(" ", "").replace(",", "-").lower()
    bold = "bold" in n
    ital = "italic" in n or "oblique" in n
    if n.startswith("courier"):
        fam = "Courier" + ("-BoldOblique" if bold and ital else "-Bold" if bold
                           else "-Oblique" if ital else "")
    elif n.startswith(("times", "timesnewroman")):
        fam = "Times-" + ("BoldItalic" if bold and ital else "Bold" if bold
                          else "Italic" if ital else "Roman")
    elif n.startswith(("helvetica", "arial")):
        fam = "Helvetica" + ("-BoldOblique" if bold and ital else "-Bold" if bold
                             else "-Oblique" if ital else "")
    else:
        return None
    return FONT_METRICS[fam][1]


_HELVETICA = FONT_METRICS["Helvetica"][1]
