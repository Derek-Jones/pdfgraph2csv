"""Executing a page's drawing operators.

pdfminer.six's PDFPageInterpreter does the work of a content-stream
interpreter: it keeps the current transformation matrix, the q/Q stack and
the text state (font, size, spacing, text and line matrices), and loads the
fonts and resources.  The operators themselves are tokenized by
tokenizer.py (or by qpdf, for content with inline images), which is many
times faster than pdfminer.six's own parser on the huge streams of plots
with 100 000+ markers.  The
subclass `ContentInterpreter` adds what plot extraction needs and pdfminer
does not keep:

  * paths are recorded (in page coordinates, in drawing order) together
    with their fill and stroke colours, fill opacity (ExtGState /ca) and
    clipping box (W / W*, which pdfminer ignores);
  * colours are converted to RGB from any colour space, including Indexed;
  * text is recorded glyph by glyph, split into separate labels where a PDF
    writer packed several into one string;
  * ZapfDingbats marker glyphs are recorded as marker symbols;
  * images are recorded as boxes (they may hide text drawn earlier);
  * a Form XObject inherits the graphics state of the page that draws it
    (as the PDF specification says; pdfminer starts it afresh);
  * text outside a Form XObject's /BBox is hidden (Sovinsky-paper-017);
  * a malformed operator is skipped instead of ending the page.

`Interpreter` collects the results of one page.
"""

from __future__ import annotations

import decimal
import hashlib
import math
import re
import sys
import zlib
from array import array
from collections.abc import Sequence
from typing import TYPE_CHECKING, Any, cast

import pikepdf
from pdfminer.pdfdevice import PDFDevice
from pdfminer.pdfinterp import PDFContentParser, PDFPageInterpreter
from pdfminer.pdftypes import PDFStream, resolve1, stream_value
from pdfminer.psparser import (
    LIT,
    PSEOF,
    PSKeyword,
    PSLiteral,
    keyword_name,
    literal_name,
)
from pdfminer.utils import apply_matrix_pt, mult_matrix

from ..context import SETTINGS
from ..geometry import (
    bbox_of,
    control_points,
    exact_sum,
    median,
    rect_of,
    transform_box,
)
from ..model import (
    RGB,
    Box,
    ColourStrip,
    Drawn,
    DrawStyle,
    ImageMark,
    MarkerShape,
    Matrix,
    Path,
    Picture,
    Point,
    Segs,
    Subpath,
    Symbol,
    Text,
    Turn,
    above_0,
)
from ..producers.recorded import (
    DINGBAT_ANCHOR,
    DINGBAT_SYMBOLS,
    PSTRICKS_DOT_SYMBOLS,
    dingbat_code,
    form_source,
    form_tool,
    is_diagram_program,
)
from ..scope import on_page_end
from ..untrusted import tolerate
from . import page_cache
from .font_shapes import FontSpec, register_fonts
from .fonts import FontInfo
from .glyphnames import to_unicode
from .images import colour_strip, read_image, rows_uneven, strip_pixels
from .shading import axis_ends, axis_fraction, shading_bbox, shading_colour
from .tint import tint_function
from .tokenizer import (
    Floats,
    InlineImageError,
    coordinate_decimals,
    has_inline_image,
    inline_images_found,
    operators,
)

ColourSpace = tuple[str, Any]   # (kind, details): see colour_space()

if TYPE_CHECKING:
    from .document import Document

IDENTITY = (1, 0, 0, 1, 0, 0)


class Interpreter:
    """Executes a page and collects, in page coordinates and drawing order:
    `paths` (painted paths), `texts` (text items), `glyph_symbols`
    (ZapfDingbats markers), `images` ((box, drawing step) of unmasked
    images, which may hide what is under them) and `image_marks` (images
    small enough to be markers)."""

    def __init__(self, doc: Document, number: int = 0) -> None:
        self.doc = doc
        self.number = number     # the page's number (for messages)
        self.paths: list[Path] = []
        self.texts: list[Text] = []
        self.glyph_symbols: list[Symbol] = []
        self.image_marks: list[ImageMark] = []
        self.colour_strips: list[ColourStrip] = []  # one-pixel images: colour bars (colourbar.py)
        self.pictures: list[Picture] = []       # big images: heat maps drawn as pictures (colourbar.py)
        self.images: list[tuple[Box, int]] = []
        self.text_shown = [0, 0]  # strings shown visible, invisible (Tr 3: OCR text over a scan)
        self.op_errors: dict[tuple[str, str], list[Any]] = {}  # (operator, exception type) -> [count, first message]
        self.skipped_forms: list[str] = []  # programs of the embedded diagrams left unread (do_Do)
        # drawing steps of the paths painted fully transparent (fill and
        # stroke alpha 0: wkhtmltopdf's and Chrome's invisible copy of every
        # marker), joined with their faces where the producer is known to
        # draw such copies (producers.merge_invisible_copies)
        self.invisible: list[int] = []
        # the forms drawn a quarter turn round or upside down on the page,
        # with that turn: figures set sideways (stages.turned_parts)
        self.turned_forms: list[tuple[Box, Turn]] = []
        # (resources id, font name, font id) -> (font details, the resources
        # and font, kept so that their ids stay theirs): do_Tf
        self._font_infos: dict[tuple[int, str, int], tuple[FontInfo, Any, Any]] = {}
        self.page_box: tuple[float, ...] | None = None    # the media box (do_sh: a backdrop shading)
        self.pattern_colours: dict[int, RGB | None] = {}  # id(pattern) -> its tile's mean colour (_pattern_colour)
        self.order = 0
        self.fonts: dict[int, FontInfo] = {}          # id(pdfminer font) -> FontInfo
        self.notes: list[str] = []  # messages printed while drawing (again on a cache hit)
        self.drawn: dict[tuple[float | None, float | None, str | None, Box | None, str | None,
                               tuple[str, str] | None, Box | None], Drawn] = {}  # one Drawn per drawing state (model.Drawn)

    def run_page(self, page: Any, ctm: Matrix | None = None) -> None:
        """Execute a pdfminer PDFPage.  Page coordinates are the PDF's own
        user space (the page's /Rotate and media box offset are not applied),
        or that space mapped by `ctm` (a page drawn turned: see
        stages.setup.page_turn)."""
        mb = resolve1(getattr(page, "mediabox", None))
        if isinstance(mb, (list, tuple)) and len(mb) == 4 and all(isinstance(resolve1(v), (int, float)) for v in mb):
            self.page_box = tuple(float(resolve1(v)) for v in mb)
        # (a page drawn before by the same code: read back - page_cache.py)
        if page_cache.cache_dir() is not None and page_cache.load(self, ctm):
            return
        interp = ContentInterpreter(self.doc.rsrcmgr, PDFDevice(self.doc.rsrcmgr), self)
        interp.render_contents(page.resources, page.contents, ctm=ctm or IDENTITY)
        if page_cache.cache_dir() is not None:
            page_cache.save(self, ctm)

    def step(self) -> int:
        """The next drawing step number (paths, texts, glyph markers and
        pictures share one numbering, in drawing order)."""
        n = self.order
        self.order += 1
        return n

    def add_strip(self, strip: ColourStrip) -> None:
        """Store a one-pixel image with the next drawing step number."""
        strip["idx"] = self.step()
        self.colour_strips.append(strip)

    def font_info(self, font: Any, spec: FontSpec) -> FontInfo:
        """FontInfo for a pdfminer font (cached)."""
        key = id(font)
        if key not in self.fonts:
            # (kept on the font itself, which lives on from page to page
            # when it is small (Document.forget_page): what it holds is the
            # font's alone - cbook1_2's 11 500 made for 600 fonts)
            info = getattr(font, "_pdfpoints_info", None)
            if info is None:
                info = FontInfo(font, spec)
                font._pdfpoints_info = info
            self.fonts[key] = info
        return self.fonts[key]


class ExtraState:
    """The parts of the graphics state that pdfminer does not keep (or
    keeps in a form not used here); saved and restored by q / Q."""

    def __init__(self) -> None:
        self.fill: RGB | None = (0.0, 0.0, 0.0)     # RGB, or None for an unknown colour
        self.stroke: RGB | None = (0.0, 0.0, 0.0)
        self.fill_cs: ColourSpace = ("gray", None)  # colour spaces, see colour_space()
        self.stroke_cs: ColourSpace = ("gray", None)
        self.ca = 1.0                     # fill opacity
        self.CA = 1.0                     # stroke opacity
        self.group_ca = 1.0               # the opacities the transparency groups being run are painted with
        self.group_CA = 1.0               # (do_Do: their products)
        self.clip: Box | None = None      # clipping box (x0, y0, x1, y1), None = page
        self.form_box: Box | None = None  # the /BBox of the Form XObjects being run (page space)
        self.form_key: str | None = None  # digest of the innermost form's content (repeated drawings)
        self.form_sheet: Box | None = None  # the innermost form's own /BBox (page space), not cut to its windows
        self.font: FontInfo | None = None  # FontInfo of the current font
        self.gs_name = ""                 # name of the last ExtGState set (drawing style)
        self.fill_pattern: str | None = None  # name of the fill colour's pattern, if one

    def copy(self) -> ExtraState:
        c = ExtraState.__new__(ExtraState)
        c.__dict__.update(self.__dict__)
        return c


_BIG_STREAM = 15000000     # a stream over 15 MB gets a note that it may take a while
_OPAQUE_ALPHA = 0.99       # fill alpha 0.99 or more is opaque
_SHADE_PAGE_FRAC = 0.5     # a shading over half the page is a backdrop (do_sh; argumentative_theory-predictions_evidence-007's bars are small)
_SHADE_STRIP_LONG = 3.0   # dm-book-596: a shaded box three times as long as wide is a colour bar
_SHADE_STRIP_SPAN = 0.5   # (its length showing half the shading's axis or more)
_SHADE_STRIP_PX = 256     # sampled as a strip of 256 colours
# (the colour space names an inline image may shorten)
_II_SPACES = {"G": "DeviceGray", "RGB": "DeviceRGB", "CMYK": "DeviceCMYK"}
_NUMBER_GAP_EMS = 0.6      # a gap over 0.6 em splits numbers set in one string
_SPACE_EMS = 0.15          # a gap over 0.15 em is a space
_HINT_MOVE_PT = 0.45       # in a word set glyph by glyph a move of under 0.45 pt is hinting (stress-ggplot-free-tight-rows: 0.40, 0.17 em of 2.4 pt)
_HINTED_SINGLES = 0.6   # pdf-stress seed 13, 5b2ca938d15d: over 0.6 of a TJ's strings of one glyph (0.83)
_TJ_SPLIT_EMS = 0.1        # a TJ move right of 0.1 em up to a space between digit strings splits numbers
_DIGIT_GROUP = re.compile(r"\d{3}(?!\d)")   # a string that starts with a group of three digits
_SCALED_NUMBER = re.compile(r"\d+(?:\.\d+)?[kKMG]")   # a number in thousands, millions ...: a label of its own
_SCALED_RUN_MIN = 3        # 3510003.3510230-006: three such strings or more in one TJ, a label each (4 or 5)
_UNIT_LABEL_CHARS = 8      # a label of a number and a unit: 8 characters or fewer
# matplotlib's Type 3 glyphs beyond the font's 256 codes, drawn as forms
# "/F1-DejaVuSans-delta" scaled to the font size / 1000 (pdf-stress bundle of
# 2026-12-17, seed 16, 375cbdd41def: "δ-shift", "ﬁeld" lost their δ and ﬁ)
_GLYPH_FORM_RE = re.compile(r"^F\d+-[^-]+-([A-Za-z0-9_.]+)$")
_TURNED_SAME_COS = 0.999   # turned glyphs joined: baselines parallel within 2.6 degrees (92592da7071a)
_TURNED_ON_EMS = 0.1       # the next glyph on the baseline within 0.1 of a size, not before the end by more
_TURNED_GAP_EMS = 0.35     # and after it within 0.35 of a size (92592da7071a: LibreOffice's 45-degree names)
_GLYPH_FORM_NEAR = 8       # joined to the texts it touches among the last 8 shown (375cbdd41def's "e" "ect")
CAP_HEIGHT = 0.7          # a glyph's top: 0.7 em above the baseline
_STRIP_MIN_PT = 20         # a colour strip is 20 pt long or more
_TILE_MAX_PIXELS = 65536   # a pattern's tile read for its colour: 65 536 pixels at most
_STRIP_ASPECT = 5          # and 5 times as long as wide
_PICTURE_MIN_PT = 30.0     # a heat-map picture is 30 pt or more each way
_PICTURE_MIN_PX = 2        # and 2 pixels or more (base R image() of a 3 x 3 matrix through cairo_pdf: one pixel a cell - pdf-stress bundle of 2026-12-15, seed 3, f14fe5c0ec9e)
_CELLS_MIN_PT = 15.0       # or 15 pt, of pixels 2 pt or more each way (b42ad769da72: 25.1 pt, 4.2 a pixel)
_CELL_MIN_PT = 2.0
_CELLS_MIN_PX = 3          # three pixels or more each way (6)
_IMAGE_MARK_MAX_PT = 30.0  # an image marker is 1 to 30 pt


_SPACED_MIN = 4            # a word set letter-spaced: four strings or more (embeddedsystems-study-181105_en-136's "Automotive": 9)
_SPACED_EMS = 0.03         # its letters 0.03 em apart or more (0.05 to 0.08)

_SPACED_MOST_EMS = 0.2     # but a gap of 0.2 em is a space all the same (0.17; 2406.11717v3-011's words, set in small capitals)


def _letter_spacing(items: Sequence[object], tc: float, font: Any) -> float:
    """How far apart (em) the letters of a TJ's words are set, by the median
    of the gaps between two letters, or 0.0 for words set as usual (Excel's
    chart text spread to its width on screen, embeddedsystems-study-
    181105_en-136: "Autom otive", 0.17 em after the m).  tc: Tc in em."""
    gaps: list[float] = []
    move, last = 0.0, ""
    for item in items:
        if isinstance(item, (int, float)):
            move -= item / 1000.0
        elif isinstance(item, bytes):
            for _code, u in font.decode(item):
                if last.isalpha() and u.isalpha():
                    gaps.append(tc + move)
                move, last = 0.0, u
    typical = median(gaps) if gaps else 0.0
    return typical if typical >= _SPACED_EMS else 0.0


_LET_GO_BYTES = 1_000_000     # a stream of a megabyte or more is not kept decoded (speed only: read again, it is decoded again)


def _content(stream: PDFStream) -> bytes:
    """A stream's content, decoded.  A big one is not kept in the stream as
    well, while its raw bytes are there to decode it from again (a page
    drawn again turned): Estimating_ANS_Acuity page 9's 24 MB stayed until
    the page's end."""
    raw = stream.rawdata
    data: bytes = stream.get_data()
    if raw is not None and len(data) >= _LET_GO_BYTES:
        stream.rawdata, stream.data = raw, None
    return data


class ContentInterpreter(PDFPageInterpreter):
    """pdfminer's interpreter, extended to record paths, colours, clipping,
    opacity, text, markers and images (see the module description)."""

    def init_resources(self, resources: dict[object, object]) -> Any:
        # (fonts of every resource dictionary are noted: a subset whose
        # glyph names are made up is read through its sibling subsets)
        if resources:
            fonts = resolve1(resources.get("Font"))
            if isinstance(fonts, dict):
                register_fonts(fonts.values())
        return super().init_resources(resources)

    MAX_DEPTH = 25                        # Form XObject nesting

    def __init__(self, rsrcmgr: Any, device: Any, page: Interpreter | None = None, depth: int = 0, inherit: tuple[Any, Any, ExtraState] | None = None) -> None:
        super().__init__(rsrcmgr, device)
        # (older pdfminer.six versions do not track nested streams)
        self.stream_ids = getattr(self, "stream_ids", set())
        self.parent_stream_ids = getattr(self, "parent_stream_ids", set())
        # (the Interpreter collecting results: always given, None only in
        # pdfminer's own calls)
        self.page = cast(Interpreter, page)
        self.depth = depth
        self.inherit = inherit            # state handed down to a Form XObject
        self.clip_next = False            # W / W*: the current path becomes a clip
        self.unit: float | None = None    # resolution of the stream's numbers (10^-decimals)
        self.tool: str | None = None      # the program that drew this content (if recorded)
        self.source: tuple[str, str] | None = None  # (Creator, Producer) of the embedded graphic run
        self.decimals: int | None = None  # decimals the stream's numbers are written with
        self.form_name = ""               # resource name of the Form XObject being run

    def dup(self) -> Any:
        return self.__class__(self.rsrcmgr, self.device, self.page, self.depth)

    def init_state(self, ctm: Matrix) -> None:
        super().init_state(ctm)
        self.start_ctm = ctm              # the stream's own space: patterns are placed in it
        self.extra = ExtraState()
        self.extra_stack: list[ExtraState] = []
        if self.inherit is not None:      # a Form XObject: continue the caller's state
            textstate, graphicstate, extra = self.inherit
            self.textstate, self.graphicstate, self.extra = textstate, graphicstate, extra

    def execute(self, streams: Sequence[object]) -> None:
        """Run the operators of the content streams.  They are tokenized one
        at a time by tokenizer.py, which is far faster than pdfminer.six's
        parser on big streams (plots with 100 000+ markers) and, unlike qpdf's
        tokenizer, does not hold the whole stream as objects in memory.
        Content with inline images is tokenized by qpdf (pikepdf), and
        pdfminer.six's parser is the fallback for content qpdf rejects.  An
        operator that fails is skipped (one malformed operator must not lose
        the page)."""
        valid = []
        self.stream_ids.clear()
        for obj in streams:
            stream = stream_value(obj)
            if stream.objid is not None and stream.objid in self.parent_stream_ids:
                continue                  # a Form XObject drawing itself
            valid.append(stream)
            if stream.objid is not None:
                self.stream_ids.add(stream.objid)
        try:
            data = b"\n".join(_content(s) for s in valid)
        except Exception as fault:  # noqa: BLE001 - malformed PDF data can raise anything
            tolerate(fault, "read.interpreter.ContentInterpreter.execute")
            self._execute_pdfminer(valid)
            return
        # coordinates are known to half a unit of their last decimal
        self.decimals = coordinate_decimals(data)
        self.unit = 10.0 ** -self.decimals
        if len(data) > _BIG_STREAM:          # say why the program is busy
            note = f"note: page {self.page.number} has {len(data) // 1000000} MB of drawing instructions; this may take a minute or two"
            self.page.notes.append(note)
            print(note, file=sys.stderr, flush=True)
        # (inline images are read here too when every image's end is found:
        # qpdf's objects for Keynote_LuigiLavazza_EmpiricalSoftEng-003's
        # 18 700 inline background tiles took half the page's time)
        if not has_inline_image(data) or inline_images_found(data):
            run = self._run_operator
            try:
                for name, operands in operators(data):
                    # path construction, by far the most common: when the
                    # tokenizer gives floats the segment is recorded directly,
                    # as pdfminer would record it
                    n = _PATH_OPERANDS.get(name)
                    if n is not None and type(operands) is Floats and len(operands) >= n:
                        self.curpath.append((name, *operands[len(operands) - n:]))  # type: ignore[arg-type]  # (a pdfminer path op; no cast in this loop)
                    elif name == "BI":
                        self._inline_image_raw(*operands)
                    else:
                        run(name, operands)
            except InlineImageError:
                pass                      # (an image's end lost: the rest unread)
            return
        try:                              # inline images: qpdf knows where they end
            # (declared as objects: the check below stays whatever pikepdf's
            # annotations promise)
            instructions: Sequence[object] = pikepdf.parse_content_stream(pikepdf.Stream(_scratch_pdf(), data))
        except Exception as fault:  # noqa: BLE001 - malformed PDF data can raise anything
            tolerate(fault, "read.interpreter.ContentInterpreter.execute")
            self._execute_pdfminer(valid)
            return
        for inst in instructions:
            if isinstance(inst, pikepdf.ContentStreamInlineImage):
                self._inline_image(inst.iimage)
                continue
            if not isinstance(inst, pikepdf.ContentStreamInstruction):
                continue
            self._run_operator(str(inst.operator), [_from_pikepdf(o) for o in inst.operands])

    def _inline_image(self, ii: Any) -> None:
        """An inline image read by pikepdf: _colour_strip with its size,
        filter names and raw data."""
        try:
            parms = ii.decode_parms or []
            parms = parms[0] if isinstance(parms, list) and parms else parms
            self._colour_strip(int(ii.width), int(ii.height), int(ii.bits_per_component),
                               [str(f).lstrip("/") for f in (ii.filters or [])], ii.read_raw_bytes(),
                               int(parms.get("/Predictor", 1)) if hasattr(parms, "get") else 1)
        except Exception as fault:  # noqa: BLE001 - malformed PDF data can raise anything
            tolerate(fault, "read.interpreter.ContentInterpreter._inline_image")
            return

    def _inline_image_raw(self, d: Any, data: bytes) -> None:
        """An inline image read by the tokenizer: _colour_strip with its
        dictionary (full key and filter names) and raw data."""
        try:
            parms = d.get("DecodeParms") or d.get("DP") or []
            parms = parms[0] if isinstance(parms, list) and parms else parms
            if self._wide_strip(d, data):
                return
            self._colour_strip(int(d.get("Width")), int(d.get("Height")), int(d.get("BitsPerComponent", 0)),
                               list(d.get("Filter") or []), data,
                               int(parms.get("Predictor", 1)) if hasattr(parms, "get") else 1)
        except Exception as fault:  # noqa: BLE001 - malformed PDF data can raise anything
            tolerate(fault, "read.interpreter.ContentInterpreter._inline_image_raw")
            return

    def _wide_strip(self, d: Any, data: bytes) -> bool:
        """An inline image several pixels across, long and narrow, each row
        one colour: a colour bar's gradient, recorded as a colour strip as
        the same image outside the stream is (do_Do).  Ghostscript writes
        small pictures inline (pdf-stress seed 20's 0586ace7de62: seaborn's
        5 x 99 pixel bar, indexed, the heat map without values).  Or a
        picture of its own (griffiths11a-030's matrix of 15 x 100 cells)."""
        w, h = int(d.get("Width")), int(d.get("Height"))
        if min(w, h) < 2 or d.get("ImageMask"):
            return False
        cs = d.get("ColorSpace")
        name = getattr(cs, "name", None)
        if name is not None:
            cs = LIT(_II_SPACES[name]) if name in _II_SPACES else self._resource("ColorSpace", cs) or cs
        attrs = {**d, "ColorSpace": cs, "Filter": [LIT(f) for f in d.get("Filter") or []]}
        picture = PDFStream(attrs, data.rstrip(b"\r\n") if attrs["Filter"] else data)
        strip = colour_strip(read_image(picture), self.ctm) if max(w, h) >= _STRIP_ASPECT * min(w, h) else None
        if not strip:
            box = transform_box(self.ctm)
            if min(w, h) >= _CELLS_MIN_PX and max(box[2] - box[0], box[3] - box[1]) >= _PICTURE_MIN_PT:
                self.page.pictures.append({"box": box, "xobj": picture, "ctm": self.ctm})
            return False
        self.page.add_strip(strip)
        return True

    def _colour_strip(self, w: int, h: int, bits: int, filters: list[str], data: bytes, predictor: int) -> None:
        """An inline image one pixel wide or tall - a colour bar's gradient
        (ggplot, Maj-Petr_PhD-077) - is recorded as a colour strip: its
        placement (ctm) and pixel colours (colourbar.py)."""
        if min(w, h) != 1 or max(w, h) < 2 or bits != 8:
            return
        if filters == ["FlateDecode"]:
            data = zlib.decompress(data)
        elif filters:
            return
        rgb = strip_pixels(bytes(data), w, h, predictor)
        if rgb:
            self.page.add_strip({"ctm": self.ctm, "w": w, "h": h, "rgb": rgb})

    def _execute_pdfminer(self, streams: Any) -> None:
        try:
            parser = PDFContentParser(streams)
        except PSEOF:
            return                        # empty page
        operands: list[Any] = []
        while True:
            try:
                _, obj = parser.nextobject()
            except PSEOF:
                break
            except Exception as fault:  # noqa: BLE001 - malformed PDF data can raise anything
                tolerate(fault, "read.interpreter.ContentInterpreter._execute_pdfminer")
                continue
            if isinstance(obj, PSKeyword):
                self._run_operator(keyword_name(obj), operands)
                operands = []
            else:
                operands.append(obj)

    def _run_operator(self, name: str, operands: list[Any]) -> None:  # (a Floats, or PDF objects)
        """Call do_<operator> with its operands (those given since the
        previous operator; colour operators use them all)."""
        handler = _HANDLERS.get((type(self), name))
        if handler is None:
            method = getattr(type(self), "do_" + name.replace("*", "_a").replace('"', "_w")
                             .replace("'", "_q"), None)
            handler = (method, method.__code__.co_argcount - 1) if method else (None, 0)
            _HANDLERS[(type(self), name)] = handler
        method, nargs = handler
        if method is None or len(operands) < nargs:
            return
        self.operands = operands
        try:
            method(self, *operands[len(operands) - nargs:]) if nargs else method(self)
        except Exception as fault:  # noqa: BLE001 - a malformed operator spoils only itself;
            tolerate(fault, "read.interpreter.ContentInterpreter._run_operator")
            # counted, so that --debug shows them (a bug in a handler would
            # otherwise pass unseen)
            errs = self.page.op_errors
            key = (name, type(fault).__name__)
            if key not in errs:
                errs[key] = [0, str(fault)[:80]]
            errs[key][0] += 1

    # -- graphics state ----------------------------------------------------
    def do_q(self) -> None:
        super().do_q()
        self.extra_stack.append(self.extra.copy())

    def do_Q(self) -> None:
        if self.gstack:
            super().do_Q()
            self.extra = self.extra_stack.pop()

    def do_w(self, linewidth: Any) -> None:
        """The width as the file writes it: the matrix is applied when a
        path is painted (_style), as PDF does.  pdfminer.six applies it here
        too from its version of 2026 on, which made every width in a scaled
        drawing too small by the scale (0.26 for 0.53, phd-thesis-048.pdf)
        and the results those of the version installed."""
        if isinstance(linewidth, (int, float)):
            self.graphicstate.linewidth = float(linewidth)

    def do_gs(self, name: Any) -> None:
        """ExtGState: only the fill and stroke opacities /ca and /CA are used."""
        eg = self._resource("ExtGState", name)
        self.extra.gs_name = literal_name(name) if not isinstance(name, str) else name
        if isinstance(eg, dict) and eg.get("ca") is not None:
            self.extra.ca = _num(resolve1(eg.get("ca")))
        if isinstance(eg, dict) and eg.get("CA") is not None:
            self.extra.CA = _num(resolve1(eg.get("CA")))

    def _resource(self, category: str, name: Any) -> Any:
        """A named resource of the current resource dictionary."""
        res = resolve1(self.resources) if self.resources else None
        if not isinstance(res, dict):
            return None
        group = resolve1(res.get(category))
        return resolve1(group.get(literal_name(name))) if isinstance(group, dict) else None

    # -- path painting and clipping ------------------------------------------
    def _paint(self, fill: bool, stroke: bool, close: bool = False) -> None:
        """Record the current path (if painted) and apply a pending clip."""
        if close:
            self.curpath.append(("h",))
        subpaths = build_subpaths(self.curpath, self.ctm)
        if fill and subpaths and self.extra.fill_pattern:
            self._pattern_strip(self.extra.fill_pattern)
            self._gradient_strip(self.extra.fill_pattern, subpaths)
        if (fill or stroke) and subpaths:
            e = self.extra
            fill_rgb = e.fill
            hatched = False
            if fill and fill_rgb is None and e.fill_pattern:
                fill_rgb = self._pattern_colour(e.fill_pattern)
                # (lines over a ground colour: a hatch, told apart from a
                # plain fill of that colour - 2512.09742v1-059's hatched
                # Control bars and their legend swatch)
                hatched = fill_rgb is not None and self._pattern_hatch(e.fill_pattern)
            self._record(subpaths, fill, stroke, fill_rgb, hatched)
        if self.clip_next and subpaths:
            # (only the clip's bounding box is kept: enough to tell which
            # plot a marker belongs to, and to keep markers clipped out of
            # view, which the user wants reported)
            b = bbox_of([q for sp in subpaths for q in control_points(sp)])
            c = self.extra.clip
            self.extra.clip = b if c is None else (max(b[0], c[0]), max(b[1], c[1]),
                                                   min(b[2], c[2]), min(b[3], c[3]))
        self.clip_next = False
        self.curpath = []

    def _record(self, subpaths: list[Subpath], fill: bool, stroke: bool, fill_rgb: RGB | None,
                hatched: bool = False) -> None:
        """Record a painted path (_paint; a shading painted in a clip box:
        do_sh)."""
        e = self.extra
        key = (_resolution(self.unit, self.ctm), _resolution(1.0, self.ctm), self.tool,
               getattr(e, "form_box", None), getattr(e, "form_key", None), self.source,
               e.form_sheet)
        draw = self.page.drawn.get(key)
        if draw is None:
            draw = self.page.drawn[key] = Drawn(*key)
        style = self._style()
        ca, CA = e.ca * e.group_ca, e.CA * e.group_CA
        if (not fill or ca <= 0.0) and (not stroke or CA <= 0.0):
            self.page.invisible.append(self.page.order)
        elif fill and ca <= 0.0 and stroke:
            # (filled and stroked with the fill wholly transparent: an
            # outline only - matplotlib's pgf open markers, fill black at
            # alpha 0 then "B": pdf-stress bundle of 2026-12-16, seed 12,
            # 388b07253ecd's open circles read filled and black)
            fill, fill_rgb = False, None
        self.page.paths.append(Path(self.page.step(), subpaths, fill, stroke, fill_rgb, e.stroke, draw,
                                    style=style, opaque=ca >= _OPAQUE_ALPHA, clip=e.clip,
                                    dash=self._dash() if stroke else None, hatched=hatched))

    def do_sh(self, name: Any) -> None:
        """A smooth shading painted in the clip box: a box filled with the
        shading's colour (read.shading.shading_colour), cut to the
        shading's BBox - a gradient-filled bar
        (argumentative_theory-predictions_evidence-007: each bar a clip
        rectangle and an axial shading, its shadow pictures round it).  A
        shading with no clip, or clipped to most of the page (a backdrop),
        or of a kind not read, paints nothing here."""
        c = self.extra.clip
        if c is None:
            return
        sh = self._resource("Shading", name)
        if sh is None:
            return
        x0, y0, x1, y1 = c
        bb = shading_bbox(sh)
        if bb is not None:
            sb = transform_box(self.ctm, bb)
            x0, y0, x1, y1 = max(x0, sb[0]), max(y0, sb[1]), min(x1, sb[2]), min(y1, sb[3])
        if x1 <= x0 or y1 <= y0:
            return
        # (the colour of the stretch of the gradient the box shows)
        t = axis_fraction(sh, tuple(self.ctm), (x0, y0, x1, y1))
        rgb = shading_colour(sh, 0.5 if t is None else t)
        if rgb is None:
            return
        pb = self.page.page_box
        if pb is not None and (x1 - x0) * (y1 - y0) >= _SHADE_PAGE_FRAC * (pb[2] - pb[0]) * (pb[3] - pb[1]):
            return
        rect = [("m", x0, y0), ("l", x1, y0), ("l", x1, y1), ("l", x0, y1), ("h",)]
        self._record(build_subpaths(rect, IDENTITY), True, False, rgb)
        self._shaded_strip(sh, (x0, y0, x1, y1))

    def _gradient_strip(self, name: str, subpaths: list[Subpath]) -> None:
        """A rectangle filled with an axial shading's pattern: a colour bar
        when it is long and narrow (_shaded_strip), as the browsers draw
        plotly's (Logemann_MSc-077).  The pattern's matrix places it in the
        space of the stream using it."""
        pat = resolve1(self._resource("Pattern", name))
        if not isinstance(pat, dict) or resolve1(pat.get("PatternType")) != 2 or len(subpaths) != 1 or (box := rect_of(subpaths[0])) is None:
            return
        pm: Any = resolve1(pat.get("Matrix")) or list(IDENTITY)
        pm = tuple(_num(resolve1(v)) for v in pm) if len(pm) == 6 else IDENTITY
        self._shaded_strip(resolve1(pat.get("Shading")), box, mult_matrix(pm, self.start_ctm))

    def _shaded_strip(self, sh: Any, box: tuple[float, float, float, float], ctm: Matrix | None = None) -> None:
        """An axial shading painted in a long, narrow box (three times as
        long as wide or more) along the box's length: a colour bar drawn
        as a gradient (dm-book-596: pgfplots' colour bars, each a form of
        one "sh" whose colours run up the bar) is recorded as a colour
        strip of _SHADE_STRIP_PX colours sampled along the box, as if it
        were the one-pixel image other programs draw (colourbar.py).
        `ctm`: the shading's space, if not the current one."""
        x0, y0, x1, y1 = box
        w, h = x1 - x0, y1 - y0
        upright = h >= w
        if min(w, h) <= 0 or max(w, h) < _SHADE_STRIP_LONG * min(w, h):
            return
        ends = axis_ends(sh, tuple(ctm or self.ctm), box, upright)
        if ends is None or abs(ends[1] - ends[0]) < _SHADE_STRIP_SPAN:
            return
        t0, t1 = ends
        n = _SHADE_STRIP_PX
        # (an image's rows run top to bottom, its columns left to right)
        ts = [t1 + (t0 - t1) * (k + 0.5) / n for k in range(n)] if upright else \
            [t0 + (t1 - t0) * (k + 0.5) / n for k in range(n)]
        rgb = [shading_colour(sh, t) for t in ts]
        if any(c is None for c in rgb) or len(set(rgb)) < 2:
            return
        self.page.add_strip({"ctm": (w, 0.0, 0.0, h, x0, y0), "w": 1 if upright else n,
                                           "h": n if upright else 1, "rgb": [c for c in rgb if c is not None]})

    def _dash(self) -> tuple[float, ...] | None:
        """The current dash pattern in page points (its dashes and gaps),
        or None for a solid line (an empty array)."""
        d = self.graphicstate.dash
        try:
            arr = resolve1(d[0]) if d else None
            if not arr:
                return None
            k = math.sqrt(abs(self.ctm[0] * self.ctm[3] - self.ctm[1] * self.ctm[2]))
            return tuple(round(float(resolve1(v)) * k, 3) for v in arr)
        except (TypeError, ValueError, IndexError):
            return None

    def _style(self) -> DrawStyle:
        """How the current path is drawn, for guessing the program that drew
        it (styles.py): (line width in page units, line cap, line join,
        decimals of the numbers, Form XObject name, ExtGState name, fill opacity).  Equal
        tuples are shared."""
        gs = self.graphicstate
        try:
            lw = round(float(gs.linewidth) * math.sqrt(abs(self.ctm[0] * self.ctm[3] -
                                                            self.ctm[1] * self.ctm[2])), 3)
        except (TypeError, ValueError):
            lw = None
        cap, join = (int(v) if isinstance(v, (int, float)) else None for v in (gs.linecap, gs.linejoin))
        t = DrawStyle(lw, cap, join, self.decimals, self.form_name, self.extra.gs_name,
                      round(self.extra.ca * self.extra.group_ca, 3))
        return _STYLES.setdefault(t, t)

    def do_S(self) -> None:
        self._paint(fill=False, stroke=True)

    def do_s(self) -> None:
        self._paint(fill=False, stroke=True, close=True)

    def do_f(self) -> None:
        self._paint(fill=True, stroke=False, close=True)

    do_F = do_f_a = do_f

    def do_B(self) -> None:
        self._paint(fill=True, stroke=True)

    do_B_a = do_B

    def do_b(self) -> None:
        self._paint(fill=True, stroke=True, close=True)

    do_b_a = do_b

    def do_n(self) -> None:
        self._paint(fill=False, stroke=False)

    def do_W(self) -> None:
        self.clip_next = True

    do_W_a = do_W

    # -- colour --------------------------------------------------------------
    # (pdfminer's colour operators take a fixed number of operands; here a
    # colour takes all operands given, as the colour space may need any
    # number)
    # (the colour operators read their operands themselves - all of them,
    # whatever the colour space - rather than take pdfminer's fixed
    # arguments: hence "type: ignore[override]" on each)
    def _set_colour(self, fill: bool, space: str | None = None) -> None:
        comps = self.operands
        e = self.extra
        if fill:
            if space:
                e.fill_cs = (space, None)
            e.fill = to_rgb(e.fill_cs, comps)
        else:
            if space:
                e.stroke_cs = (space, None)
            e.stroke = to_rgb(e.stroke_cs, comps)

    def do_g(self) -> None:                 # type: ignore[override]
        self._set_colour(fill=True, space="gray")

    def do_G(self) -> None:                 # type: ignore[override]
        self._set_colour(fill=False, space="gray")

    def do_rg(self) -> None:                 # type: ignore[override]
        self._set_colour(fill=True, space="rgb")

    def do_RG(self) -> None:                 # type: ignore[override]
        self._set_colour(fill=False, space="rgb")

    def do_k(self) -> None:                 # type: ignore[override]
        self._set_colour(fill=True, space="cmyk")

    def do_K(self) -> None:                 # type: ignore[override]
        self._set_colour(fill=False, space="cmyk")

    def do_sc(self) -> None:
        self._set_colour(fill=True)

    def do_scn(self) -> None:
        """A fill colour; in a Pattern space, a pattern by name."""
        ops = self.operands
        self.extra.fill_pattern = literal_name(ops[-1]) if ops and isinstance(ops[-1], PSLiteral) \
            else None
        self._set_colour(fill=True)

    def do_SC(self) -> None:
        self._set_colour(fill=False)

    do_SCN = do_SC

    def do_cs(self, name: Any) -> None:
        self.extra.fill_cs = colour_space(name, self._resource("ColorSpace", name))
        self.extra.fill = (0.0, 0.0, 0.0)
        self.extra.fill_pattern = None

    def do_CS(self, name: Any) -> None:
        self.extra.stroke_cs = colour_space(name, self._resource("ColorSpace", name))
        self.extra.stroke = (0.0, 0.0, 0.0)

    # -- text ------------------------------------------------------------------
    def do_Tf(self, fontid: Any, fontsize: Any) -> None:
        """Select a font; an undefined font shows no text."""
        if literal_name(fontid) not in self.fontmap:
            self.textstate.font = None
            self.extra.font = None
            return
        super().do_Tf(fontid, fontsize)
        # (the font's details found once per resource dictionary and name:
        # TSE19-006's 101 000 marker glyphs each select the font anew)
        key = (id(self.resources), literal_name(fontid), id(self.textstate.font))
        info = self.page._font_infos.get(key)
        if info is None:
            spec = self._resource("Font", fontid) or {}
            info = self.page._font_infos[key] = (self.page.font_info(self.textstate.font, spec), self.resources,
                                            self.textstate.font)
        self.extra.font = info[0]

    def do_BT(self) -> None:
        super().do_BT()
        self._bt_turned: Text | None = None   # (no turned text shown yet in this BT: _join_turned)
        self._own_tm = False

    def do_Tm(self, a: Any, b: Any, c: Any, d: Any, e: Any, f: Any) -> None:
        super().do_Tm(a, b, c, d, e, f)
        self._own_tm = True                   # (the next text placed by a matrix of its own: _join_turned)

    def _join_turned(self, text: Text) -> bool:
        """A turned glyph set by a matrix of its own (LibreOffice's slanted
        names: each glyph a Tm and a Tj in one BT - pdf-stress bundle of
        2026-12-18, seed 17, 92592da7071a's "Ant setting 1" at 45 degrees
        read as fragments "g", "tin", "t", ...): joined to the turned text
        shown before it in the same BT when it starts where that one ended,
        along its baseline (within a third of a size, a space beyond 0.15)
        and on it (within 0.1 of a size).  Only glyphs placed by a Tm of
        their own: text moved within one matrix is the words step's
        (apiace-jwe-2024-033's turned "7·10^-2", TeX's spacing about the
        dot).  Whether it was joined."""
        prev: Text | None = getattr(self, "_bt_turned", None)
        self._bt_turned = text
        if prev is None or prev is not (self.page.texts[-1] if self.page.texts else None):
            return False
        size = text.size
        if abs(prev.size - size) > 0.05 * size:
            return False
        dx, dy = prev.p1[0] - prev.p0[0], prev.p1[1] - prev.p0[1]
        ex, ey = text.p1[0] - text.p0[0], text.p1[1] - text.p0[1]
        n0, n1 = math.hypot(dx, dy), math.hypot(ex, ey)
        if n0 <= 0 or n1 <= 0 or (dx * ex + dy * ey) / (n0 * n1) < _TURNED_SAME_COS:
            return False
        ux, uy = dx / n0, dy / n0
        gx, gy = text.p0[0] - prev.p1[0], text.p0[1] - prev.p1[1]
        along, across = gx * ux + gy * uy, -gx * uy + gy * ux
        if abs(across) > _TURNED_ON_EMS * size or not -_TURNED_ON_EMS * size <= along <= _TURNED_GAP_EMS * size:
            return False
        prev.text = prev.text + (" " if along > _SPACE_EMS * size else "") + text.text
        prev.p1 = text.p1
        prev.glyphs = (prev.glyphs or []) + (text.glyphs or [])
        self._bt_turned = prev
        return True

    def do_TJ(self, seq: Any) -> None:
        if self.textstate.font is not None and self.extra.font is not None:
            self.show(seq if isinstance(seq, list) else [seq])

    def show(self, items: Sequence[object]) -> None:
        """Show text.  Glyphs are positioned one by one (Tc, Tw, Tz, TJ
        adjustments) and the string is split into separate text items
        wherever the visible gap between consecutive glyphs exceeds the font
        size, so labels that a PDF writer packed into one TJ/Tj with wide
        character spacing come out as separate labels (e.g. Acrobat
        Distiller's "[(-)6404(1)83(13)-55(57)]TJ").  Space characters only
        move the pen; a space character or a gap wider than 0.15 em inside a
        piece becomes a single space, so words stay joined.  ZapfDingbats
        marker glyphs are recorded as marker symbols instead of text."""
        ts = self.textstate
        font: Any = self.extra.font
        self.page.text_shown[1 if ts.render == 3 else 0] += 1
        fs, tc, tw, rise = ts.fontsize, ts.charspace, ts.wordspace, ts.rise
        th = ts.scaling / 100.0               # horizontal scaling
        lx, ly = ts.linematrix
        # text space -> page: the line matrix, advanced along the line
        base = mult_matrix(mult_matrix((1, 0, 0, 1, lx, ly), ts.matrix), self.ctm)
        pen = 0.0                             # current glyph origin, text space units
        pieces: list[list[Any]] = []  # [text, start, end, glyphs]
        last_end = None
        saw_space = False                     # a space character since the previous glyph
        # (a Type 3 font's em in text space units: fonts._type3_em)
        efs = fs * getattr(font, "em", 1.0)
        em = abs(efs * th) or 1.0
        tj_move = 0.0                         # TJ moves since the last string, em
        # (a TJ of single glyphs is one word set glyph by glyph, its moves
        # hinting: cairo's ggplot2 labels at 3 pt, [(7)-111(5)] - no two
        # numbers to split; pdf-stress bundle of 2026-12-17, seed 16,
        # ea2cbfc5b7ad read "7 5")
        strings = [it for it in items if isinstance(it, bytes)]
        # (or all but a few, two glyphs needing no move between them: "(5)
        # -111 (e) -110 (-0) -111 (5)", seed 13's 5b2ca938d15d at 1 pt)
        singles = sum(1 for it in strings if len(list(font.decode(it))) == 1) if len(strings) > 1 else 0
        glyph_by_glyph = singles > 0 and (singles == len(strings) or singles > _HINTED_SINGLES * len(strings))
        # (in the units it was set in: a figure drawn twice as large has its
        # moves so too - seed 13's 86b7b2d49a6b, "P 1")
        hint = _HINT_MOVE_PT / (min(math.hypot(base[0], base[1]), math.hypot(ts.matrix[0], ts.matrix[1])) or 1.0) \
            if glyph_by_glyph else 0.0
        # (tick labels in one run, a space apart or set back over each other:
        # "[(13.2k)145 (13.4k)145 (13.6k)...]", 3510003.3510230-006)
        space = max(_SPACE_EMS * em, hint)
        if len(strings) >= _SPACED_MIN and min((it for it in items if isinstance(it, (int, float))), default=0) < 1000 * (tc / (efs or 1.0) - _SPACE_EMS):
            space = max(space, min(_SPACE_EMS + _letter_spacing(items, tc / (efs or 1.0), font), _SPACED_MOST_EMS) * em)
        scaled_run = len(strings) >= _SCALED_RUN_MIN and \
            all(_SCALED_NUMBER.fullmatch("".join(u for _, u in font.decode(it))) for it in strings)
        for item in items:
            if isinstance(item, (int, float)):        # TJ adjustment, 1/1000 em
                pen += -item / 1000.0 * fs * th
                tj_move += -item / 1000.0
                continue
            if not isinstance(item, bytes):
                continue
            decoded = list(font.decode(item))
            # two numbers in one TJ, moved apart (cairo: reportlab's
            # touching log labels "(1000000) -125 (1000000000)" in the
            # user's reportlab-svg-rsvg-sigdigits; digits are never kerned
            # apart, and a string of three digits after a thin space is a
            # thousands group)
            first = "".join(u for _, u in decoded)
            # (a move of a space or more makes a space, as before: "1990
            # 1995 ..." in one run is cut at its ticks later - 2017_End-of-
            # Moores-Law-004)
            split_tj = not glyph_by_glyph and _TJ_SPLIT_EMS <= tj_move < _SPACE_EMS and bool(pieces) and \
                pieces[-1][0][-1:].isdigit() and \
                first[:1].isdigit() and not _DIGIT_GROUP.match(first) or scaled_run and bool(pieces)
            tj_move = 0.0
            for code, u in decoded:
                w = font.width(code, u) / 1000.0
                if font.pstricks_dots and (dot := PSTRICKS_DOT_SYMBOLS.get(font.diffs.get(code) or "")) and \
                        ts.render not in (3, 7):
                    self.dingbat_marker(-1, base, pen, th, dot, (0.0, 0.0))
                    last_end = None
                elif font.dingbats and (dc := dingbat_code(code, u)) is not None and ts.render not in (3, 7):
                    self.dingbat_marker(dc, base, pen, th)
                    last_end = None                   # a marker separates text
                elif not font.dingbats and u.isspace():
                    saw_space = True
                elif not font.dingbats and u == "\ufffd" and not font.two_byte and font.glyph_outline(code) == []:
                    # (a Type 3 glyph that draws nothing is a space:
                    # pdftocairo's copies of matplotlib's Type 3 fonts map
                    # every glyph to U+FFFD - pdf-stress seed 20,
                    # 0586ace7de62)
                    saw_space = True
                elif not font.dingbats and u in ("", "\ufffd") and ts.render in (0, 2, 4, 6) and \
                        (outline := font.glyph_outline(code)):
                    # a glyph nothing names (no ToUnicode entry, no cmap, no
                    # glyph names): drawn as the filled outline it is, to be
                    # read by its shape as outlined text (pdf-stress bundle
                    # of 2026-12-16, seed 12, 0a974017c9aa's digits)
                    # (a glyph of no outline stays a character: horowitz2014-
                    # 004's range dash in an Identity font, read as a dash
                    # between numbers later)
                    self._glyph_path(outline, base, pen, fs, th, rise)
                    last_end = None
                    saw_space = False
                elif not font.dingbats:
                    gend = pen + w * fs * th          # end of the visible glyph
                    # (numbers set wider apart than a space, 0.6 em, are
                    # separate labels: Seongmin-PhD-036's tick labels 1000
                    # ... 3500 in one run, 0.84 em apart)
                    # (and short labels of a number and a unit: boxer 31's
                    # "2 d" and "8 w" in one run, 0.87 em apart)
                    numgap = pieces and last_end is not None and pen - last_end > _NUMBER_GAP_EMS * em and \
                        (pieces[-1][0][-1:].isdigit() or (len(pieces[-1][0]) <= _UNIT_LABEL_CHARS and
                                                          any(c.isdigit() for c in pieces[-1][0]))) and \
                        (u.isdigit() or u in "-\u2212.")
                    if last_end is None or not pieces or abs(pen - last_end) > em or numgap or split_tj:
                        pieces.append([u, pen, gend, [(u, pen, gend)], split_tj])
                    else:
                        if saw_space or pen - last_end > space:
                            pieces[-1][0] += " "
                        pieces[-1][0] += u
                        pieces[-1][2] = gend
                        pieces[-1][3].append((u, pen, gend))
                    last_end = gend
                    saw_space = False
                    split_tj = False
                pen += (w * fs + tc + (tw if (code == 32 and not font.two_byte) else 0)) * th
        size = math.hypot(base[2] * efs, base[3] * efs)
        if not size:                          # (no height, nothing to see: every later step's texts have a size)
            pieces = []
        for txt, s0, s1, gl, apart in pieces:
            # (invisible text with no letter or digit is no label, only a
            # mark: TikZ's position marks, a "." in mode 3 at every picture
            # - SoftwareCostEstMetricsManualDefenseSystems-103's ". ." ended
            # the caption and named a series; invisible words stay, OCR text
            # over a scan or over glyphs drawn as outlines)
            if ts.render == 3 and not any(ch.isalnum() for ch in txt):
                continue
            p0 = apply_matrix_pt(base, (s0, rise))
            top = apply_matrix_pt(base, (s0, rise + CAP_HEIGHT * efs))
            text: Text = Text(
                text=txt, p0=p0, p1=apply_matrix_pt(base, (s1, rise)),
                up=(top[0] - p0[0], top[1] - p0[1]), size=above_0(size),
                font=font.name, rgb=self.extra.fill, clip=self.extra.clip,
                form_box=getattr(self.extra, "form_box", None),
                # each glyph: (char, start point, end point) on the page
                glyphs=[(c, apply_matrix_pt(base, (a, rise)), apply_matrix_pt(base, (b, rise)))
                           for c, a, b in gl],
                idx=self.page.step())
            if apart:                         # (moved apart from the number before it)
                text.apart = True
            turned = abs(base[1]) > 1e-6 * abs(base[0]) or abs(base[2]) > 1e-6 * abs(base[3])
            if turned and len(pieces) == 1 and getattr(self, "_own_tm", False) and self._join_turned(text):
                continue
            self.page.texts.append(text)
        ts.linematrix = (lx + pen, ly)
        self._own_tm = False

    def _glyph_path(self, outline: list[list[tuple[float, float]]], base: Matrix, pen: float, fs: float, th: float,
                    rise: float) -> None:
        """A glyph's outline (1/1000 em) at pen position `pen`, recorded as a
        path filled in the fill colour."""
        ops: list[tuple[Any, ...]] = []
        for contour in outline:
            for k, (gx, gy) in enumerate(contour):
                x, y = apply_matrix_pt(base, (pen + gx / 1000.0 * fs * th, rise + gy / 1000.0 * fs))
                ops.append(("m" if k == 0 else "l", x, y))
            ops.append(("h",))
        subpaths = build_subpaths(ops, (1.0, 0.0, 0.0, 1.0, 0.0, 0.0))
        if subpaths:
            self._record(subpaths, True, False, self.extra.fill)

    def dingbat_marker(self, code: int, base: Matrix, pen: float, th: float,
                       glyph: tuple[MarkerShape, tuple[int, int, int, int]] | None = None,
                       anchor: tuple[float, float] | None = None) -> None:
        """A ZapfDingbats marker glyph at pen position `pen` (or another
        font's marker glyph: its shape and box, and its centre in em)."""
        ts, e = self.textstate, self.extra
        fs, rise = ts.fontsize, ts.rise
        shape, (bx0, by0, bx1, by1) = glyph or DINGBAT_SYMBOLS[code]
        if anchor is not None:
            cxg, cyg = anchor
        elif SETTINGS.glyph_centre == "bbox":
            cxg, cyg = (bx0 + bx1) / 2000.0, (by0 + by1) / 2000.0
        else:
            cxg, cyg = DINGBAT_ANCHOR
        c = apply_matrix_pt(base, (pen + cxg * fs * th, rise + cyg * fs))
        e0 = apply_matrix_pt(base, (pen + bx0 / 1000.0 * fs * th, rise + by0 / 1000.0 * fs))
        e1 = apply_matrix_pt(base, (pen + bx1 / 1000.0 * fs * th, rise + by1 / 1000.0 * fs))
        filled = ts.render in (0, 2, 4, 6)    # modes 0/2/4/6 fill the glyph; 1/5 stroke it
        marker: Symbol = Symbol(
            res=_resolution(self.unit, base), tool=self.tool,
            # (the glyph's place is written in user space: the CTM's scale
            # carries the program's rounding to the page, not the font size)
            scale=_resolution(1.0, self.ctm),
            shape=shape, cx=c[0], cy=c[1],
            size=max(abs(e1[0] - e0[0]), abs(e1[1] - e0[1])),
            filled=filled, rgb=e.fill if filled else e.stroke, clip=e.clip,
            idx=self.page.step())
        self.page.glyph_symbols.append(marker)

    # -- XObjects ----------------------------------------------------------------
    _PATTERN_IMAGE = re.compile(
        rb"^\s*q\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)"
        rb"\s+cm\s*/(\S+)\s+Do\s+Q\s*$")

    _PATTERN_TILE = re.compile(
        rb"^\s*(?:/\S+\s+gs\s+)?q\s+([-\d.]+\s+){6}cm\s*/(\S+)\s+Do\s+Q\s*$")

    def _pattern_colour(self, name: str) -> RGB | None:
        """The colour a fill with a tiling pattern shows: the mean of the
        one picture its tile places (not a strip: _pattern_strip); with a
        shading pattern, the shading's middle colour; or None.
        Office fills hatched bars and their legend swatch so
        (Google-consumer-workloads-data-movement-004's grey "Other", a
        64 x 64 picture of stripes): one colour names them alike."""
        pat = resolve1(self._resource("Pattern", name))
        if isinstance(pat, dict) and resolve1(pat.get("PatternType")) == 2:
            # a shading pattern: the colour at its middle (experimental_
            # psychology-book-450's shiny balls, each a radial gradient from
            # a white highlight to its line's colour)
            return shading_colour(resolve1(pat.get("Shading")))
        if not isinstance(pat, PDFStream) or resolve1(pat.get("PatternType")) != 1:
            return None
        known = self.page.pattern_colours
        if id(pat) in known:
            return known[id(pat)]
        known[id(pat)] = None
        try:
            data = pat.get_data()
            m = self._PATTERN_TILE.match(data)
            if not m:
                known[id(pat)] = _ground_colour(pat, data)
                return known[id(pat)]
        except Exception as fault:  # noqa: BLE001 - malformed PDF data can raise anything
            tolerate(fault, "read.interpreter.ContentInterpreter._pattern_colour")
            return None
        res = resolve1(pat.get("Resources")) or {}
        xobjs = resolve1(res.get("XObject")) if isinstance(res, dict) else None
        img = resolve1(xobjs.get(m.group(2).decode("latin-1"))) if isinstance(xobjs, dict) else None
        if not isinstance(img, PDFStream) or literal_name(img.get("Subtype") or "") != "Image":
            return None
        w, h = resolve1(img.get("Width")), resolve1(img.get("Height"))
        if not isinstance(w, int) or not isinstance(h, int) or w * h > _TILE_MAX_PIXELS:
            return None
        image = read_image(img)
        # (a tile of level stripes in two colours is a hatch, no strip:
        # 3297663.3310314-007's yellow "Store Bound")
        if image is None or len(set(image[2])) > _HATCH_COLOURS and colour_strip(image, IDENTITY):
            return None
        _w, _h, rgb, alpha = image
        wt = exact_sum(alpha) if alpha else float(len(rgb))
        if not rgb or wt <= 0:
            return None
        known[id(pat)] = cast(RGB, tuple(exact_sum(c[k] * (alpha[i] if alpha else 1.0) for i, c in enumerate(rgb)) / wt
                                         for k in range(3)))
        return known[id(pat)]

    def _pattern_hatch(self, name: str) -> bool:
        """Whether a tiling pattern is a hatch: its tile filled with one
        colour, then lines stroked over it (_ground_colour's form)."""
        pat = resolve1(self._resource("Pattern", name))
        if not isinstance(pat, PDFStream) or resolve1(pat.get("PatternType")) != 1:
            return False
        try:
            data = pat.get_data()
        except Exception as fault:  # noqa: BLE001 - malformed PDF data can raise anything
            tolerate(fault, "read.interpreter.ContentInterpreter._pattern_hatch")
            return False
        return _ground_colour(pat, data) is not None and bool(_HATCH_LINES_RE.search(data))

    def _pattern_strip(self, name: str) -> None:
        """A fill with a tiling pattern that only places an image: a colour
        bar when the image is a strip (Mohamed_Rakha_PhD-072: Cairo draws
        ggplot's gradient as a clip box filled with pattern p6, whose
        content is "q 3 0 0 21 0 0 cm /x9 Do Q", a 3 x 21 image).  The
        pattern matrix places it in the space of the stream using it; it is
        cut to the clip box (the image runs a row past each end of the
        visible bar, and is three times as wide)."""
        pat = self._resource("Pattern", name)
        if not isinstance(pat, PDFStream) or resolve1(pat.get("PatternType")) != 1:
            return
        try:
            m = self._PATTERN_IMAGE.match(pat.get_data())
        except Exception as fault:  # noqa: BLE001 - malformed PDF data can raise anything
            tolerate(fault, "read.interpreter.ContentInterpreter._pattern_strip")
            return
        if not m:
            return
        res = resolve1(pat.get("Resources")) or {}
        xobjs = resolve1(res.get("XObject")) if isinstance(res, dict) else None
        img = resolve1(xobjs.get(m.group(7).decode("latin-1"))) if isinstance(xobjs, dict) else None
        if not isinstance(img, PDFStream) or literal_name(img.get("Subtype") or "") != "Image":
            return
        cm: Any = tuple(float(v) for v in m.groups()[:6])
        pm: Any = resolve1(pat.get("Matrix")) or list(IDENTITY)
        pm = tuple(_num(resolve1(v)) for v in pm) if len(pm) == 6 else IDENTITY
        ctm = mult_matrix(mult_matrix(cm, pm), self.start_ctm)
        strip = colour_strip(read_image(img), ctm)
        if not strip:
            return
        strip["ctm"] = _crop_strip(strip, ctm, self.extra.clip)
        a, b, c, d, _e, _f = strip["ctm"]
        if max(abs(a) + abs(c), abs(b) + abs(d)) >= _STRIP_MIN_PT:
            self.page.add_strip(strip)

    def _glyph_form(self, name: str, xobj: PDFStream) -> bool:
        """A form that is one glyph of matplotlib's Type 3 text (its name
        "F1-DejaVuSans-uni03BC" naming the glyph, placed upright at the
        text's start by a scale of size / 1000): recorded as that letter, a
        text of its own that the words step joins to its neighbours.
        Whether it was taken."""
        m = _GLYPH_FORM_RE.match(name)
        if not m:
            return False
        letter = to_unicode(m.group(1))
        if not letter or len(letter) != 1 or not letter.isprintable() or letter.isspace():
            return False
        a, b, c, d, e, f = self.ctm
        if abs(b) > 1e-9 * abs(a) or abs(c) > 1e-9 * abs(a) or a <= 0 or abs(a - d) > 1e-6 * a:
            return False                      # (only upright glyphs: no slanted or turned text)
        try:
            data = xobj.get_data()
        except Exception as fault:  # noqa: BLE001 - (an unreadable glyph: drawn as a form)
            tolerate(fault, "read.interpreter.ContentInterpreter._glyph_form")
            return False
        xs = [float(v) for v in re.findall(rb"(-?[\d.]+)\s+-?[\d.]+\s+[mlc]\b", data)]
        if not xs:
            return False
        # (its advance: the outline's extent plus a side bearing as wide as
        # the left one)
        width = max(xs) + max(0.0, min(xs))
        size = a * 1000.0                     # (glyph units: 1/1000 em)
        p0 = (e, f)
        p1 = (e + width * a, f)
        text: Text = Text(
            text=letter, p0=p0, p1=p1, up=(0.0, CAP_HEIGHT * size), size=above_0(size),
            font=name.split("-")[1], rgb=self.extra.fill, clip=self.extra.clip,
            form_box=getattr(self.extra, "form_box", None),
            glyphs=[(letter, p0, p1)], idx=self.page.step())
        self._join_glyph(text)
        return True

    def _join_glyph(self, g: Text) -> None:
        """A glyph form's letter joined to the texts of its label it touches
        on its line, before and after ("e" + "ﬀ" + "ect": the text runs
        either side were set first, the glyph after them), else recorded
        alone."""
        texts = self.page.texts
        size = g.size
        tol = _SPACE_EMS * size

        def level(t: Text) -> bool:
            return (abs(t.size - size) <= 0.05 * size and abs(t.p0[1] - g.p0[1]) <= tol
                    and abs(t.p1[1] - t.p0[1]) <= tol and t.p1[0] > t.p0[0])
        left = right = None
        for k in range(len(texts) - 1, max(-1, len(texts) - 1 - _GLYPH_FORM_NEAR), -1):
            t = texts[k]
            if not level(t):
                continue
            if left is None and abs(t.p1[0] - g.p0[0]) <= tol:
                left = k
            elif right is None and abs(t.p0[0] - g.p1[0]) <= tol:
                right = k
        if left is None and right is None:
            texts.append(g)
            return
        parts = [texts[left]] if left is not None else []
        parts.append(g)
        if right is not None:
            parts.append(texts[right])
        joined = parts[0].copy()
        joined.text = "".join(t.text for t in parts)
        joined.p0, joined.p1 = parts[0].p0, parts[-1].p1
        joined.glyphs = [gl for t in parts for gl in t.glyphs or []]
        joined.idx = min(t.idx for t in parts)
        for k in sorted((k for k in (left, right) if k is not None), reverse=True):
            del texts[k]
        texts.append(joined)

    def do_Do(self, xobjid: Any) -> None:
        """Run a Form XObject (with its own matrix and resources, inheriting
        this graphics state), or note where an image was placed."""
        xobj = resolve1(self.xobjmap.get(literal_name(xobjid)))
        if not isinstance(xobj, PDFStream):
            return
        subtype = literal_name(xobj.get("Subtype")) if xobj.get("Subtype") else ""
        if subtype == "Form" and self._glyph_form(literal_name(xobjid), xobj):
            return
        if subtype == "Form" and is_diagram_program(form_tool(xobj)):
            # a diagram embedded from a program that draws no charts
            # (Graphviz): not read at all, its paths would only cost memory
            # and time (langdon_2022_complex_systems-011)
            self.page.skipped_forms.append(form_tool(xobj))
            self.page.order += 1
            return
        if subtype == "Form" and self.depth < self.MAX_DEPTH:
            matrix = resolve1(xobj.get("Matrix")) or IDENTITY
            if not (isinstance(matrix, list) and len(matrix) == 6):
                matrix = IDENTITY
            matrix = tuple(_num(resolve1(x)) for x in matrix)
            res = resolve1(xobj.get("Resources")) or self.resources
            extra = self.extra.copy()
            group = resolve1(xobj.get("Group"))
            if isinstance(group, dict) and literal_name(group.get("S")) == "Transparency":
                # a transparency group is painted as a whole with the
                # opacities current at its Do, which start again at 1
                # inside it (1209.1411v2-012: Illustrator's "Scaling
                # Regime" band, opaque turquoise in a group painted at 10%)
                extra.group_ca, extra.group_CA = extra.group_ca * extra.ca, extra.group_CA * extra.CA
                extra.ca = extra.CA = 1.0
            # the form's /BBox clips what it draws (Sovinsky-paper-017: a
            # whole A4 page of a Stata graph and its old caption "Figure 4:
            # ..." in a form whose box holds just the graph).  It is kept
            # apart from the clip and used only to hide text: as a clip it
            # gave every mark of a figure the figure's box, and the markers
            # of log-inset's insets went to the main graph
            bb = resolve1(xobj.get("BBox"))
            if isinstance(bb, list) and len(bb) == 4:
                try:
                    bb = [_num(resolve1(v)) for v in bb]
                    m = mult_matrix(matrix, self.ctm)
                    cs = [apply_matrix_pt(m, (u, v)) for u in (bb[0], bb[2]) for v in (bb[1], bb[3])]
                    b = (min(c[0] for c in cs), min(c[1] for c in cs),
                         max(c[0] for c in cs), max(c[1] for c in cs))
                    try:
                        extra.form_key = hashlib.sha1(xobj.get_rawdata() or b"").hexdigest()
                    except Exception as fault:  # noqa: BLE001 - (an unreadable stream: no key)
                        tolerate(fault, "read.interpreter.ContentInterpreter.do_Do")
                        extra.form_key = None
                    extra.form_sheet = b
                    if turn := _quarter_turn(m):
                        self.page.turned_forms.append((b, turn))
                    c = getattr(extra, "form_box", None)
                    extra.form_box = b if c is None else (max(b[0], c[0]), max(b[1], c[1]),
                                                          min(b[2], c[2]), min(b[3], c[3]))
                except (TypeError, ValueError):
                    pass
            sub = self.__class__(self.rsrcmgr, self.device, self.page, self.depth + 1,
                                 (self.textstate.copy(), self.graphicstate.copy(), extra))
            sub.parent_stream_ids.update(self.parent_stream_ids | self.stream_ids)
            # an embedded graphic that records its own program (innermost wins)
            sub.tool = form_tool(xobj) or self.tool
            sub.source = form_source(xobj) or self.source
            sub.form_name = literal_name(xobjid) if not isinstance(xobjid, str) else xobjid
            sub.render_contents(res, [xobj], ctm=mult_matrix(matrix, self.ctm))
        elif subtype == "Image":
            box = transform_box(self.ctm)
            # an image with a soft mask, a mask or drawn as a stencil (a
            # translucent watermark over the page) hides nothing for sure
            if not (xobj.get("SMask") or xobj.get("Mask") or resolve1(xobj.get("ImageMask"))):
                self.page.images.append((box, self.page.order))
            ww, hh = resolve1(xobj.get("Width")), resolve1(xobj.get("Height"))
            if isinstance(ww, int) and isinstance(hh, int) and max(ww, hh) >= 2 and \
                    max(ww, hh) >= _STRIP_ASPECT * min(ww, hh) and max(box[2] - box[0], box[3] - box[1]) >= _STRIP_MIN_PT:
                # (a few rows looked at first: a big picture is no strip)
                strip = None if rows_uneven(xobj) else colour_strip(read_image(xobj), self.ctm)
                if strip:
                    self.page.add_strip(strip)
            # (or a long narrow picture, its pixels varying across: a colour
            # key whose stretches are labelled - charts.colour_key,
            # variability-ibm-2006-002's 14 x 106 pixel bar)
            long_side, short_side = max(box[2] - box[0], box[3] - box[1]), min(box[2] - box[0], box[3] - box[1])
            # (or a smaller one of big pixels, a cell each: pdf-stress seed
            # 13's b42ad769da72, 7 x 6 pixels over 54.7 x 25.1 pt)
            cells = isinstance(ww, int) and isinstance(hh, int) and min(ww, hh) >= _CELLS_MIN_PX and \
                short_side >= _CELLS_MIN_PT and short_side >= _CELL_MIN_PT * max(min(ww, hh), 1)
            if (short_side >= _PICTURE_MIN_PT or cells or
                    (long_side >= _STRIP_MIN_PT and long_side >= _STRIP_ASPECT * short_side > 0)) and \
                    isinstance(ww, int) and isinstance(hh, int) and min(ww, hh) >= _PICTURE_MIN_PX:
                # (a heat map drawn as a picture: read only if a graph's
                # plot is filled by it - heat_tiles.image_tiles)
                self.page.pictures.append({"box": box, "xobj": xobj, "ctm": self.ctm})
            if 1.0 <= max(box[2] - box[0], box[3] - box[1]) <= _IMAGE_MARK_MAX_PT:
                # small enough to be a marker drawn as a picture (Excel for
                # Mac draws gradient-filled markers this way): image_marks.py
                self.page.image_marks.append({"box": box, "xobj": xobj, "ctm": self.ctm, "clip": self.extra.clip,
                                              "tool": self.tool, "idx": self.page.step()})
            else:
                self.page.order += 1


_TURN_FLAT = 1e-3   # a form's matrix a quarter turn: its other terms under a thousandth of its scale


def _quarter_turn(m: Matrix) -> Turn:
    """The turn of a matrix that places a form 90, -90 or 180 degrees
    round, not mirrored; else 0."""
    a, b, c, d = m[:4]
    size = max(abs(a), abs(b), abs(c), abs(d))
    if a * d - b * c <= 0:
        return 0
    if max(abs(a), abs(d)) <= _TURN_FLAT * size:
        return 90 if b > 0 else -90
    if max(abs(b), abs(c)) <= _TURN_FLAT * size and a < 0:
        return 180
    return 0


def _crop_strip(strip: ColourStrip, ctm: Matrix, clip: Box | None) -> Matrix:
    """The placement (unit square -> page) of colour strip `strip`, placed
    by `ctm`, cut to clip box `clip`: across, to the clip's width; along,
    to the pixels whose centres the clip shows (the strip's rgb shortened
    to them).  Unchanged if the placement is not upright or there is no
    clip."""
    a, b, c, d, e, f = ctm
    if clip is None or abs(b) > 1e-9 or abs(c) > 1e-9 or a == 0 or d == 0:
        return ctm
    x0, x1 = sorted((e, e + a))
    y0, y1 = sorted((f, f + d))
    cx0, cy0, cx1, cy1 = max(x0, clip[0]), max(y0, clip[1]), min(x1, clip[2]), min(y1, clip[3])
    if cx1 <= cx0 or cy1 <= cy0:
        return ctm
    n = len(strip["rgb"])
    if strip["h"] >= strip["w"]:          # upright: pixel i's centre at v = 1 - (i + 0.5) / n
        keep = [i for i in range(n) if cy0 <= f + d * (1 - (i + 0.5) / n) <= cy1]
        if len(keep) < 2:
            return ctm
        i0, i1 = keep[0], keep[-1] + 1
        strip["rgb"] = strip["rgb"][i0:i1]
        strip["h"] = i1 - i0
        lo_v, hi_v = 1 - i1 / n, 1 - i0 / n
        return (cx1 - cx0, 0.0, 0.0, d * (hi_v - lo_v), cx0, f + d * lo_v)
    keep = [i for i in range(n) if cx0 <= e + a * ((i + 0.5) / n) <= cx1]
    if len(keep) < 2:
        return ctm
    i0, i1 = keep[0], keep[-1] + 1
    strip["rgb"] = strip["rgb"][i0:i1]
    strip["w"] = i1 - i0
    return (a * (i1 - i0) / n, 0.0, 0.0, cy1 - cy0, e + a * i0 / n, cy0)


@on_page_end
def close_scratch() -> None:
    """Close the scratch document of content streams as each page ends.
    qpdf keeps every stream made in a document until the document is
    closed: the page's whole content stayed, 25 MB a page of
    Phister_DataProcessingTechEcon_2ed_1979-265-272's scans (memory
    outside Python's own)."""
    while _SCRATCH:
        _SCRATCH.pop().close()
_STYLES: dict[DrawStyle, DrawStyle] = {}  # shared drawing-style tuples


def _resolution(unit: float | None, m: Matrix) -> float | None:
    """The page-space size of one unit of the last decimal of the numbers
    drawn with matrix m (None when unknown)."""
    if unit is None:
        return None
    return unit * math.sqrt(abs(m[0] * m[3] - m[1] * m[2]))


_HANDLERS: dict[tuple[type, str], tuple[Any, int]] = {}  # (class, operator) -> (method, operand count)
_PATH_OPERANDS = {"m": 2, "l": 2, "c": 6, "v": 4, "y": 4}
_SCRATCH: list[Any] = []


def _scratch_pdf() -> Any:
    """An empty pikepdf document to hold content streams for tokenizing."""
    if not _SCRATCH:
        _SCRATCH.append(pikepdf.new())
    return _SCRATCH[0]


def _from_pikepdf(o: Any) -> Any:
    """A pikepdf operand as the Python value pdfminer.six would produce:
    numbers as int/float, names as PSLiteral, strings as bytes, arrays as
    lists and dictionaries as dicts."""
    t = type(o)
    if t is int or t is float or t is bool:
        return o
    if t is decimal.Decimal:
        return float(o)
    if isinstance(o, pikepdf.Name):
        return LIT(str(o)[1:])
    if isinstance(o, pikepdf.String):
        return bytes(o)
    if isinstance(o, pikepdf.Array):
        # (by index: newer pikepdf annotates Array.__iter__ as returning an
        # Iterable, which mypy will not loop over)
        return [_from_pikepdf(o[i]) for i in range(len(o))]
    if isinstance(o, pikepdf.Dictionary):
        return {str(k)[1:]: _from_pikepdf(v) for k, v in o.items()}
    return None


def build_subpaths(curpath: list[tuple[Any, ...]], ctm: Matrix) -> list[Subpath]:
    """pdfminer's path segments (user space) -> subpaths in page
    coordinates: [{start, segs: [("l", p) | ("c", p1, p2, p3)], closed}].
    A segment after a close-path starts a new subpath at the current point.
    Subpaths without segments (a bare move-to, as Inkscape writes after
    every shape) draw nothing and are left out: kept, their zero-size box
    on a marker's edge looked like a hole and made the marker a letter."""
    # each subpath built as [start, closed, kind bytes, coordinates], its
    # segments written straight into the compact form (model.Segs)
    built: list[list[Any]] = []
    sub: list[Any] | None = None
    cur: Point | None = None
    ma, mb, mc, md, me, mf = ctm

    def P(x: float, y: float) -> Point:
        # (the segments' coordinates are floats: pdfminer and
        # ContentInterpreter.execute only record parsed numbers)
        return (ma * x + mc * y + me, mb * x + md * y + mf)

    def new_sub(pt: Point) -> list[Any]:
        s: list[Any] = [pt, False, bytearray(), array("d")]
        built.append(s)
        return s

    for seg in curpath:
        op = seg[0]
        if op == "c":                         # the common case first
            if sub is None:
                sub = new_sub(cur or P(0.0, 0.0))
            _, x1, y1, x2, y2, x3, y3 = seg
            cur = (ma * x3 + mc * y3 + me, mb * x3 + md * y3 + mf)
            sub[2].append(_C_SEG)
            sub[3].extend((ma * x1 + mc * y1 + me, mb * x1 + md * y1 + mf,
                           ma * x2 + mc * y2 + me, mb * x2 + md * y2 + mf, cur[0], cur[1]))
            continue
        a = seg[1:]
        if op == "m":
            cur = P(a[0], a[1])
            sub = new_sub(cur)
        elif op == "l":
            if sub is None:
                sub = new_sub(cur or P(0.0, 0.0))
            cur = P(a[0], a[1])
            sub[2].append(_L_SEG)
            sub[3].extend(cur)
        elif op in ("v", "y"):
            if sub is None:
                sub = new_sub(cur or P(0.0, 0.0))
            if op == "v":                     # first control point = current point
                p1, p2, p3 = cur or P(0.0, 0.0), P(a[0], a[1]), P(a[2], a[3])
            else:                             # y: second control point = end point
                p1, p2, p3 = P(a[0], a[1]), P(a[2], a[3]), P(a[2], a[3])
            sub[2].append(_C_SEG)
            sub[3].extend((*p1, *p2, *p3))
            cur = p3
        elif op == "h" and sub is not None:
            sub[1] = True
            cur = sub[0]
            sub = None
    return [Subpath(b[0], Segs.raw(b[2], b[3]), b[1]) for b in built if b[2]]


_L_SEG, _C_SEG = ord("l"), ord("c")


# -- colour spaces ------------------------------------------------------------
_DEVICE = {"DeviceGray": "gray", "G": "gray", "CalGray": "gray",
           "DeviceRGB": "rgb", "RGB": "rgb", "CalRGB": "rgb", "Lab": "rgb",
           "DeviceCMYK": "cmyk", "CMYK": "cmyk"}


def colour_space(name: Any, spec: object) -> ColourSpace:
    """(kind, details) of a colour space given by name and its resource
    entry: kind is gray, rgb, cmyk, indexed (details: base space and lookup
    table), separation (details: colorant name, alternate space, tint
    transform as read by read.tint) or unknown (patterns, DeviceN: their
    colours count as unknown)."""
    name = literal_name(name) if not isinstance(name, str) else name
    if name in _DEVICE:
        return (_DEVICE[name], None)
    return _colour_space_obj(spec)


def _colour_space_obj(cs: object) -> ColourSpace:
    # (an array, a name - PSLiteral, /DeviceRGB given as the resource -, a
    # reference to either, or None: typeguard found the name, 2026-12-14)
    cs = resolve1(cs)
    if cs is None:
        return ("unknown", None)
    if not isinstance(cs, list):
        n = literal_name(cs) if not isinstance(cs, str) else cs
        return (_DEVICE.get(n, "unknown"), None)
    if not cs:
        return ("unknown", None)
    kind = literal_name(resolve1(cs[0]))
    if kind == "ICCBased" and len(cs) > 1:
        st = resolve1(cs[1])
        ncomp = resolve1(st.get("N")) if isinstance(st, PDFStream) else 3
        return {1: ("gray", None), 3: ("rgb", None), 4: ("cmyk", None)}.get(ncomp, ("unknown", None))
    if kind in ("CalRGB", "Lab"):
        return ("rgb", None)
    if kind == "CalGray":
        return ("gray", None)
    if kind == "Separation" and len(cs) > 3:
        # (a spot colour: its tint transform into the alternate space -
        # BehavioralNetworkScience-303's R dots in /Black, {0 0 0 4 -1 roll})
        colorant = resolve1(cs[1])
        cname = literal_name(colorant) if not isinstance(colorant, str) else colorant
        return ("separation", (cname, _colour_space_obj(cs[2]), tint_function(cs[3])))
    if kind in ("Indexed", "I") and len(cs) > 3:
        base = _colour_space_obj(cs[1])
        lookup = resolve1(cs[3])
        if isinstance(lookup, PDFStream):
            lookup = lookup.get_data()
        return ("indexed", (base, lookup if isinstance(lookup, bytes) else b""))
    return ("unknown", None)


_GROUND_RE = re.compile(rb"([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+rg\s+(?:/\S+\s+gs\s+)?"
                        rb"([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+re\s+f\*?\s")
_GROUND_DO_RE = re.compile(rb"^\s*(?:q\s+)?/(\S+)\s+Do\s*(?:Q\s*)?$")
_HATCH_LINES_RE = re.compile(rb"[-\d.]+\s+[-\d.]+\s+m\s+[-\d.]+\s+[-\d.]+\s+l")   # a hatch: lines (m ... l) in its tile
_HATCH_COLOURS = 2     # a hatch's tile: two colours (3297663.3310314-007); a colour bar's has more
_GROUND_COVER = 0.99   # a ground fills 99% of the tile's box or more


def _ground_colour(pat: Any, data: bytes) -> RGB | None:
    """The colour of a hatched tiling pattern: its tile filled all over
    with one colour (in RGB) before the hatching is stroked over it - in
    the pattern's own content or in the one form it draws
    (diss_finalfinal-067's bars, blue, orange and dark red under black
    hatching, each tile a form "0 0 0.545 rg ... 0 0 7200 7200 re f"
    then its lines); None for any other tile."""
    box = resolve1(pat.get("BBox"))
    m = _GROUND_DO_RE.match(data)
    if m:
        res = resolve1(pat.get("Resources")) or {}
        xobjs = resolve1(res.get("XObject")) if isinstance(res, dict) else None
        form = resolve1(xobjs.get(m.group(1).decode("latin-1"))) if isinstance(xobjs, dict) else None
        if not isinstance(form, PDFStream) or literal_name(form.get("Subtype") or "") != "Form":
            return None
        data = form.get_data()
        box = resolve1(form.get("BBox")) or box
    if not isinstance(box, list) or len(box) != 4:
        return None
    try:
        bx0, by0, bx1, by1 = (float(resolve1(v)) for v in box)
    except (TypeError, ValueError):
        return None
    area = abs(bx1 - bx0) * abs(by1 - by0)
    g = _GROUND_RE.search(data)
    if not g or area <= 0:
        return None
    try:
        r, gr, b, x, y, w, h = (float(v) for v in g.groups())
    except ValueError:
        return None
    # (the fill covers the box)
    ox = max(0.0, min(x + max(w, 0), max(bx0, bx1)) - max(x + min(w, 0), min(bx0, bx1)))
    oy = max(0.0, min(y + max(h, 0), max(by0, by1)) - max(y + min(h, 0), min(by0, by1)))
    if ox * oy < _GROUND_COVER * area or not all(0 <= c <= 1 for c in (r, gr, b)):
        return None
    return (r, gr, b)


def to_rgb(cs: ColourSpace, comps: Sequence[object]) -> RGB | None:  # (operands: numbers, or a pattern name)
    """Colour operands in a colour space -> (r, g, b) in 0..1, or None."""
    kind, extra = cs
    c = [_num(x) for x in comps if isinstance(x, (int, float))]
    try:
        if kind == "gray" and len(c) >= 1:
            return (c[0], c[0], c[0])
        if kind == "rgb" and len(c) >= 3:
            return (c[0], c[1], c[2])
        if kind == "cmyk" and len(c) >= 4:
            return ((1 - c[0]) * (1 - c[3]), (1 - c[1]) * (1 - c[3]), (1 - c[2]) * (1 - c[3]))
        if kind == "indexed" and len(c) >= 1:
            base, lookup = extra
            nb = {"gray": 1, "rgb": 3, "cmyk": 4}.get(base[0], 3)
            i = int(c[0]) * nb
            return to_rgb(base, [b / 255.0 for b in lookup[i:i + nb]])
        if kind == "separation" and len(c) >= 1:
            cname, alt, fn = extra
            vals = fn(c[0]) if fn is not None else None
            if vals is not None:
                rgb = to_rgb(alt, vals)
                if rgb is not None:
                    return rgb
            if cname in ("Black", "All"):
                return (1.0 - c[0], 1.0 - c[0], 1.0 - c[0])
    except Exception as fault:  # noqa: BLE001 - malformed PDF data can raise anything
        tolerate(fault, "read.interpreter.to_rgb")
    return None


def _num(x: object) -> float:
    """A number of the file's, else 0 (what it holds may be anything)."""
    return float(x) if isinstance(x, (int, float)) else 0.0
