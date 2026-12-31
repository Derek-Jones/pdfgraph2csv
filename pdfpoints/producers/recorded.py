"""Which program drew a graph, from what the PDF records.

A plot embedded in a document (LaTeX's \\includegraphics, InDesign, ...) is
usually kept as a Form XObject, and pdfTeX copies the embedded file's
document information into it (/PTEX.InfoDict: Creator, Producer); other
programs may attach XMP metadata (xmp:CreatorTool) to the XObject.  A PDF
that is itself a plot (written by R, matplotlib, ...) says so in its own
document information.

Creator names the program that made the content; Producer the one that
wrote the PDF.  Programs that only convert or print to PDF (Ghostscript,
Acrobat Distiller, printer drivers, PDF libraries) say nothing about how a
graph was drawn and are not reported.  The document's own Creator/Producer
is used only when it names a plotting program: a LaTeX or Word document
containing a chart does not tell which program drew the chart.
`document_record` and `form_tool` / `form_source` read these records.

Also here, facts about plotting programs' PDF writers that the reading
relies on: the ZapfDingbats marker glyphs of R's pdf() device and where
their data point is (DINGBAT_SYMBOLS, DINGBAT_ANCHOR), and the coordinate
rounding of R's and matplotlib's writers (_TOOL_ACCURACY).
"""

from __future__ import annotations

import re
from typing import Any

from pdfminer.pdftypes import PDFStream, resolve1

from ..model import GraphGeometry, GraphText, MarkerShape, Path, Symbol
from ..scope import PageCache
from ..spatial import SortedIndex
from ..untrusted import tolerate

# programs that convert, print or merely write PDF
_CONVERTER = re.compile(
    r"ghostscript|distiller|pscript\d*\.dll|adobeps|pdfium|quartz pdfcontext|"
    r"print to pdf|cairo\b|pdf ?library|pdflib|itext|ps2pdf|epstopdf|dvipdf|"
    r"pdfwriter|pdf ?printer|cutepdf|primopdf|bullzip|nitro pro|foxit|"
    r"skia/pdf|microsoft: print|pdfcreator|qt \d|macos version", re.IGNORECASE)

# plotting and statistics programs (for the document-level information)
_PLOTTING = re.compile(
    r"^r( \d|$)|\bmatplotlib\b|\bgnuplot\b|\bmatlab\b|\boctave\b|\bexcel\b|"
    r"\borigin(lab|pro)?\b|\bmathematica\b|\bwolfram\b|\bstata\b|^sas\b|\bspss\b|"
    r"\bprism\b|\bgraphpad\b|\bsigmaplot\b|\bigor\b|\bgrace\b|\bveusz\b|\bplotly\b|"
    r"\bbokeh\b|\bmaple\b|\bjmp\b|\bminitab\b|\btableau\b|\bjulia\b|\bs-plus\b|"
    r"^s graphics|\bstatistica\b|\bgretl\b|\beviews\b|\bkaleidagraph\b|\bscilab\b|"
    r"\blabview\b|\bggplot|\bseaborn\b|\bvega\b|\bpgfplots\b|\bgle\b|\bpyx\b|"
    r"\bqtiplot\b|\bscidavis\b|\blabplot\b|\bdatagraph\b|\bdeltagraph\b|\bstatgraphics\b",
    re.IGNORECASE)


def _info_text(info: dict[str, Any], key: str) -> str:
    """The string kept under `key` ("Creator", "Producer") in a document
    information dictionary, decoded; "" when the key is missing or holds
    no string (AD1200437-035's flowchart: a /PTEX.InfoDict with neither)."""
    v = resolve1(info.get(key))
    return _decode(v) if isinstance(v, bytes) else v if isinstance(v, str) else ""


def _clean(raw: str) -> str:
    """A Creator/Producer string tidied for output: no surrounding
    parentheses, no web address, single spaces."""
    if not raw:
        return ""
    s = " ".join(raw.replace("\x00", "").split())
    s = re.sub(r"\\([()\\])", r"\1", s)          # escapes left in by the writer
    if s.startswith("(") and s.endswith(")"):
        s = s[1:-1].strip()
    s = re.sub(r"[.;,]?\s*Operating System:.*$", "", s, flags=re.IGNORECASE)   # MATLAB
    # a trailing web address, also in parentheses: "Inkscape 1.1.2 (https://inkscape.org)"
    s = re.sub(r",?\s*\(?\s*(https?://|www\.)[^\s)]*\)?\s*$", "", s).strip(" ,;")
    return s


def _decode(b: bytes) -> str:
    if b.startswith(b"\xfe\xff"):
        return b[2:].decode("utf-16-be", "replace")
    if b.startswith(b"\xff\xfe"):
        return b[2:].decode("utf-16-le", "replace")
    try:
        return b.decode("utf-8")
    except UnicodeDecodeError:
        return b.decode("latin-1")


def raw_info_string(s: str) -> str:
    """A /Creator or /Producer string as written (the ends
    trimmed), for the producer profiles' regular expressions, which were
    made from such strings (producers.profiles)."""
    return s.replace("\x00", "").strip()


def tool_name(creator: str, producer: str, creator_tool: str = "") -> str:
    """The program a Creator / Producer / xmp:CreatorTool triple names as
    having made the content, or "" if they only name converters."""
    c = _clean(creator)
    p = _clean(producer)
    x = _clean(creator_tool)
    # Acrobat's Office add-in names the Office program it ran in
    for s in (c, p, x):
        m = re.search(r"PDFMaker.*\bfor (Microsoft )?(Excel|Word|PowerPoint)", s, re.IGNORECASE)
        if m:
            return "Microsoft " + m.group(2).capitalize()
    c = "" if _CONVERTER.search(c) else c
    p = "" if _CONVERTER.search(p) else p
    x = "" if _CONVERTER.search(x) else x
    if c and p and p.lower().startswith(c.lower()) and len(p) > len(c):
        return p                          # "R" + "R 4.0.2": the version too
    return c or x or p


def is_plotting_program(name: str) -> bool:
    return bool(name) and bool(_PLOTTING.search(name))


# programs that draw node-and-edge diagrams only, never a chart with axes
# (an embedded graphic they made is not read: langdon_2022_complex_systems-
# 011's eight Graphviz trees of 25 001 nodes, 400 000 paths, took 1 GB and
# 18 s to find no graph)
_DIAGRAM_ONLY = re.compile(r"^graphviz\b|^dot\b", re.IGNORECASE)


def is_diagram_program(name: str) -> bool:
    """Whether `name` is a program that draws only node-and-edge diagrams
    (Graphviz), never a graph with axes."""
    return bool(name) and bool(_DIAGRAM_ONLY.search(name))


_CREATOR_TOOL = re.compile(rb"CreatorTool(?:>|=\")([^<\"]*)")


def xmp_creator_tool(xmp_bytes: bytes) -> str:
    m = _CREATOR_TOOL.search(xmp_bytes)
    return _decode(m.group(1)) if m else ""


# -- the tool recorded for the paths of one graph -----------------------------

class PathsByX:
    """The paths of a page sorted by the x of their first point, to hand
    each graph only those in its column (pages of small multiples have
    hundreds of graphs and tens of thousands of paths)."""

    def __init__(self, paths: list[Path]) -> None:
        self.index = SortedIndex(list(enumerate(paths)), key=lambda kp: kp[1].subpaths[0].start[0])

    def between(self, lo: float, hi: float) -> list[Path]:
        """The paths whose first point has lo <= x <= hi, in drawing order."""
        return [p for _, p in sorted(self.index.between(lo, hi), key=lambda kp: kp[0])]


def document_record(pdf: Any) -> tuple[str, tuple[str, str]]:
    """What a PDF records of its own making (pikepdf's document): the
    plotting program that wrote the file itself (a PDF that is a plot),
    from its document information or XMP metadata - "" when the file names
    no plotting program (a LaTeX or Word document, say) - and its
    (Creator, Producer) strings as written, for the producer profiles
    (producers.profiles)."""
    try:
        info = pdf.docinfo
        creator, producer = str(info.get("/Creator", "")), str(info.get("/Producer", ""))
    except Exception as fault:  # noqa: BLE001 - malformed PDF data can raise anything
        tolerate(fault, "producers.recorded.document_record")
        creator = producer = ""
    xmp = ""
    try:
        if "/Metadata" in pdf.Root:
            xmp = xmp_creator_tool(pdf.Root.Metadata.read_bytes())
    except Exception as fault:  # noqa: BLE001 - malformed PDF data can raise anything
        tolerate(fault, "producers.recorded.document_record")
    name = tool_name(creator, producer, xmp)
    return (name if is_plotting_program(name) else "",
            (raw_info_string(creator), raw_info_string(producer)))


# id(XObject stream) -> (the stream, its tool name, its (Creator, Producer))
_FORMS: PageCache[int, tuple[Any, str, tuple[str, str] | None]] = PageCache()


def _form_record(xobj: Any) -> tuple[Any, str, tuple[str, str] | None]:
    """What an embedded graphic (pdfminer's Form XObject) records of its
    making, read once a page: form_tool, form_source."""
    key = id(xobj)
    if key not in _FORMS:
        name: str = ""
        src: tuple[str, str] | None = None
        try:
            info = resolve1(xobj.get("PTEX.InfoDict"))
        except Exception as fault:  # noqa: BLE001 - malformed PDF data can raise anything
            tolerate(fault, "producers.recorded._form_record")
            _FORMS[key] = (xobj, name, src)
            return _FORMS[key]
        try:
            if isinstance(info, dict):
                name = tool_name(_info_text(info, "Creator"), _info_text(info, "Producer"))
            if not name:
                meta = resolve1(xobj.get("Metadata"))
                if isinstance(meta, PDFStream):
                    name = tool_name("", "", xmp_creator_tool(meta.get_data()))
        except Exception as fault:  # noqa: BLE001 - malformed PDF data can raise anything
            tolerate(fault, "producers.recorded._form_record")
            name = ""
        try:
            if isinstance(info, dict):
                c, p = (raw_info_string(_info_text(info, k)) for k in ("Creator", "Producer"))
                src = (c, p) if p else None
        except Exception as fault:  # noqa: BLE001 - malformed PDF data can raise anything
            tolerate(fault, "producers.recorded._form_record")
            src = None
        _FORMS[key] = (xobj, name, src)          # (the stream keeps its id valid)
    return _FORMS[key]


def form_tool(xobj: Any) -> str:
    """The program that made an embedded graphic, from the document
    information pdfTeX keeps (/PTEX.InfoDict) or its XMP metadata; "" if
    none is recorded."""
    return _form_record(xobj)[1]


def form_source(xobj: Any) -> tuple[str, str] | None:
    """The (Creator, Producer) strings of an embedded graphic, as pdfTeX
    keeps them (/PTEX.InfoDict), for matching against the producer
    profiles (producers.profiles); None if none is recorded."""
    return _form_record(xobj)[2]


# Symbol glyphs of the ZapfDingbats font that plotting programs use as
# markers (R's pdf() device draws every circle as character 108, "a71").
# code -> (shape, glyph bounding box in 1/1000 em from the Adobe AFM file).
#
# Where is the data point?  Plotting programs place every Dingbats marker so
# that the data point is at (0.396, 0.347) em from the glyph origin - the
# centre of the circle glyph a71 - whatever the glyph.  This was verified on
# a file with '+' (a27) markers whose underlying data are integers: with this
# anchor both circles and pluses land on integers to the same tiny residual,
# while the plus glyph's own bounding-box centre (0.380, 0.346) em is off by
# 0.016 em.  SETTINGS.glyph_centre = "bbox" (option --glyph-centre bbox) uses each
# glyph's bounding-box centre instead.
DINGBAT_ANCHOR = (0.396, 0.347)


DINGBAT_SYMBOLS: dict[int, tuple[MarkerShape, tuple[int, int, int, int]]] = {
    59: ("plus", (35, 0, 725, 692)),          # a27 open centre cross (U+271B)
    # a71: the AFM says 705 for the top; R's pdf() device centres its circles
    # with 708 (centre at 0.396, 0.347 em), which is used here.
    108: ("circle", (35, -14, 757, 708)),     # a71 black circle
    110: ("square", (35, 0, 726, 691)),       # a73 black square
    115: ("triangle", (35, 0, 858, 705)),     # a76 black up-pointing triangle
    116: ("triangle", (35, -14, 858, 692)),   # a77 black down-pointing triangle
    117: ("diamond", (35, -14, 754, 705)),    # a78 black diamond
}

# An embedded subset of the font may give its glyphs other codes (pdfTeX
# re-encodes R's ZapfDingbatsITC: sarroRE15-008 shows the a71 circle as
# code 33); its glyph names still decode to these characters.
DINGBAT_BY_UNICODE = {"\u271b": 59, "\u25cf": 108, "\u25a0": 110, "\u25b2": 115,
                      "\u25bc": 116, "\u25c6": 117}


# PSTricks draws its dots (\psdots, dotstyle=*) as glyphs of its own font,
# PSTricksDotFont, by glyph name: the bullet a filled circle centred on its
# origin, a font size across (FontBBox -500 -500 500 533; the user's
# pdf-stress seed 18, 384976004587).
PSTRICKS_DOT_SYMBOLS: dict[str, tuple[MarkerShape, tuple[int, int, int, int]]] = {
    "Bullet": ("circle", (-500, -500, 500, 500)),
    "SolidSquare": ("square", (-450, -450, 450, 450)),        # (pdf-stress seed 25's 06ee7f40b359)
    "SolidDiamond": ("diamond", (-429, -743, 429, 743)),      # (seed 27's ce43981cd991)
}


def dingbat_code(code: int, u: str) -> int | None:
    """The standard ZapfDingbats code of a marker glyph shown with `code`
    decoding to `u`, or None: by the character when it is one of the
    marker glyphs, else by the code."""
    if u in DINGBAT_BY_UNICODE:
        return DINGBAT_BY_UNICODE[u]
    return code if code in DINGBAT_SYMBOLS else None


GRAPH_MARGIN = 0.05  # a graph's paths: inside its box plus 5%


def graph_tool(g: GraphGeometry, paths: list[Path], glyph_symbols: list[Symbol]) -> str:
    """The program that drew a graph, as recorded for the embedded graphic
    its paths were drawn in: the most common one among the paths (and
    Dingbats markers) inside the graph's box (a page may hold graphs from
    several programs, and a graph's box may overlap the document's own
    rules and text).  "" if none is recorded."""
    x0, y0, x1, y1 = g["rect"]
    mx, my = GRAPH_MARGIN * (x1 - x0), GRAPH_MARGIN * (y1 - y0)
    count: dict[str, int] = {}
    for p in paths:
        t = p.draw.tool
        if not t:
            continue
        sp = p.subpaths[0]
        x, y = sp.start
        if x0 - mx <= x <= x1 + mx and y0 - my <= y <= y1 + my:
            count[t] = count.get(t, 0) + 1
    for s in glyph_symbols:
        t = s.tool
        if t and x0 <= s.cx <= x1 and y0 <= s.cy <= y1:
            count[t] = count.get(t, 0) + 1
    return max(count, key=lambda t: (count[t], t)) if count else ""


# How finely the programs whose PDF writers are known round the
# coordinates they write, in their own user space units (multiplied by the
# CTM's scale to give page units).  The user asked for values to carry the
# digits the program's accuracy justifies when it is known (unless
# --digits says otherwise).
#   R, pdf() device: every coordinate "%.2f" (grDevices devPS.c: PDF_Line,
#     PDF_Polyline, PDF_Polygon, PDF_Path, PDF_Rect, PDF_Circle's Bezier
#     points, the Tm of text and Dingbats markers).
#   matplotlib: paths through _path.convert_to_string with precision 6
#     (backend_pdf.pathOperations); markers placed by cm with "%.10f"
#     (pdfRepr), their outlines - which give their centres - 6 decimals.
_TOOL_ACCURACY = (
    (re.compile(r"^R(?: \d|$)"), 0.01),
    (re.compile(r"(?i)^matplotlib\b"), 1e-6),
)
_UNIT_FRAC = 0.5  # a tool's accuracy is refused when the PDF's unit is under half of it


def tool_accuracy(g: GraphText, unit: float | None = None) -> float | None:
    """The rounding (user space units) of the coordinates written by the
    program that drew graph g, as recorded for the graphic its paths were
    drawn in (tools.graph_tool: the embedded PDF's own producer when pdfTeX
    kept it); None when no program is recorded or its accuracy is not
    known.  The style guess (styles.score_tool) is no knowledge: the
    synthetic test plots look like R's but are not its output, and a
    program that rewrote the graphic (Adobe Illustrator) keeps its own
    rounding.  Numbers written finer than the program writes them (`unit`,
    one unit of their last decimal, under half its rounding) were not
    written by it: the synthetic plots, 3 decimals under R's name."""
    tool = g["tool"].strip()
    for pat, acc in _TOOL_ACCURACY:
        if pat.match(tool):
            return None if unit is not None and unit < _UNIT_FRAC * acc else acc
    return None
