"""Opening a PDF file.

pikepdf (the qpdf library) reads the file: it repairs damaged
cross-reference tables and object offsets, and decrypts files protected
with RC4, AES-128 or AES-256 (user or owner password).  Streams whose data
cannot be decoded are emptied, with a warning, so that one corrupt stream
does not lose a page.  The cleaned, decrypted file is written to memory and
parsed by pdfminer.six, whose content-stream interpreter and font handling
the rest of the program uses (see interpreter.py).
"""

from __future__ import annotations

import hashlib
import io
import logging
import re
import zlib

import pikepdf

from .page_cache import cache_dir as page_cache_dir
from pdfminer.pdfdocument import PDFDocument
from pdfminer.pdfinterp import PDFResourceManager
from pdfminer.pdfpage import PDFPage
from pdfminer.pdfparser import PDFParser
from pdfminer.pdftypes import PDFStream, resolve1

from .fonts import forget_fonts
from .interpreter import forget_forms
from .tools import is_plotting_program, tool_name, xmp_creator_tool
from typing import Any, Iterator

# pdfminer reports every oddity of a file through logging; the program
# reports what matters itself
logging.getLogger("pdfminer").setLevel(logging.CRITICAL)

# filters that qpdf decodes (image codecs such as DCT are left alone)
_DECODABLE = {"/FlateDecode", "/Fl", "/LZWDecode", "/LZW", "/ASCII85Decode", "/A85",
              "/ASCIIHexDecode", "/AHx", "/RunLengthDecode", "/RL"}


class PasswordError(ValueError):
    pass


def _reason(e: Any) -> str:
    """qpdf's message without the name of the in-memory stream."""
    return re.sub(r"^stream <[^>]*>: ", "", str(e).strip())


def _salvage_flate(obj: Any, names: list[str]) -> bytes:
    """The part of a damaged Flate stream that does decompress, or b""."""
    if names not in (["/FlateDecode"], ["/Fl"]) or "/DecodeParms" in obj:
        return b""                         # (predictors would need undoing too)
    try:
        return zlib.decompressobj().decompress(obj.read_raw_bytes())
    except zlib.error:
        return b""


def _predicted_image(obj: Any) -> bool:
    """Is stream obj an image whose data carry a predictor (/DecodeParms
    with /Predictor 2 or more)?"""
    try:
        if obj.get("/Subtype") != pikepdf.Name.Image:
            return False
        parms = obj.get("/DecodeParms")
        if isinstance(parms, pikepdf.Array):
            parms = parms[0] if len(parms) else None
        if not isinstance(parms, pikepdf.Dictionary):
            return False
        # (no plain default: newer pikepdf annotates get's default as an Object)
        pred = parms.get("/Predictor")
        return pred is not None and int(pred) >= 2
    except (TypeError, ValueError, pikepdf.PdfError):
        return False


class Document:
    """A PDF file, ready for interpretation: `pages()` lists its pages
    (pdfminer PDFPage objects), `rsrcmgr` caches the fonts of the page
    being read (forget_page lets them go) and `warnings` collects problems
    worth telling the user about."""

    def __init__(self, data: bytes, password: bytes = b"") -> None:
        if not data.startswith(b"%PDF") and b"%PDF" not in data[:1024]:
            raise ValueError("not a PDF file")
        self.warnings = []
        # (the file's identity, for the cache of drawn pages: page_cache.py)
        self.digest = hashlib.sha256(data).hexdigest() if page_cache_dir() else None
        pdf = self._open(data, password)
        self.tool = self._document_tool(pdf)
        self._empty_corrupt_streams(pdf)
        buf = io.BytesIO()
        try:
            pdf.save(buf, encryption=False)           # decrypted, repaired
        except pikepdf.PdfError as e:
            raise ValueError("the file is damaged beyond repair (%s)" % _reason(e)) from None
        buf.seek(0)
        self.rsrcmgr = PDFResourceManager(caching=True)
        self._pages = list(PDFPage.create_pages(PDFDocument(PDFParser(buf))))
        if not self._pages:
            raise ValueError("no pages found (damaged file?)")

    @staticmethod
    def _open(data: bytes, password: bytes) -> Any:
        """Open with pikepdf.  A password that fails is retried as empty
        (it may be the owner password of a file anyone may open)."""
        try:
            return pikepdf.open(io.BytesIO(data), password=password)
        except pikepdf.PasswordError:
            if password:
                try:
                    return pikepdf.open(io.BytesIO(data), password=b"")
                except pikepdf.PasswordError:
                    raise PasswordError("the password is not correct for this file") from None
            raise PasswordError("the file is encrypted and needs a password "
                                "(use --password)") from None
        except pikepdf.PdfError as e:
            raise ValueError("the file is damaged beyond repair (%s)" % _reason(e)) from None

    def _empty_corrupt_streams(self, pdf: Any) -> None:
        """Decode every stream once; one that fails is replaced by an empty
        stream and reported."""
        for obj in pdf.objects:
            if not isinstance(obj, pikepdf.Stream):
                continue
            filters = obj.get("/Filter")
            if filters is None:
                continue
            # (an Array by index: newer pikepdf annotates its __iter__ as
            # returning an Iterable, which mypy will not loop over)
            names = [str(filters[i]) for i in range(len(filters))] if isinstance(filters, pikepdf.Array) \
                else [str(filters)]
            if not all(n in _DECODABLE for n in names):
                continue
            try:
                data = obj.read_bytes()
                if names in (["/FlateDecode"], ["/Fl"]) and _predicted_image(obj):
                    # an image with a PNG or TIFF predictor, its predictor
                    # undone here by qpdf and stored again without one:
                    # pdfminer would undo it in Python, byte by byte
                    # (2407.03385v3's 15 016 x 1 252 pictures: 12 s each)
                    obj.write(zlib.compress(data, 1), filter=pikepdf.Name.FlateDecode)
                    if "/DecodeParms" in obj:
                        del obj["/DecodeParms"]
            except pikepdf.PdfError as e:
                data = _salvage_flate(obj, names)
                if data:                       # a truncated Flate stream: keep what decodes
                    obj.write(data)
                    continue
                # qpdf's own warning says what is wrong with the data
                why = [w for w in pdf.get_warnings() if "error decoding stream" in w]
                reason = why[-1].rsplit(": ", 1)[-1] if why else _reason(e)
                self.warn("a corrupt %s stream was skipped (%s)" % (
                    "/".join(n.lstrip("/") for n in names), reason))
                obj.write(b"")

    @staticmethod
    def _document_tool(pdf: Any) -> str:
        """The plotting program that wrote the file itself (a PDF that is a
        plot), from its document information or XMP metadata; "" when the
        file names no plotting program (a LaTeX or Word document, say)."""
        try:
            info = pdf.docinfo
            creator, producer = str(info.get("/Creator", "")), str(info.get("/Producer", ""))
        except MemoryError:            # (running out is no fault of the file: memory.py)
            raise
        except Exception:
            creator = producer = ""
        xmp = ""
        try:
            if "/Metadata" in pdf.Root:
                xmp = xmp_creator_tool(pdf.Root.Metadata.read_bytes())
        except MemoryError:            # (running out is no fault of the file: memory.py)
            raise
        except Exception:
            pass
        name = tool_name(creator, producer, xmp)
        return name if is_plotting_program(name) else ""

    def forget_page(self) -> None:
        """Let the fonts read for a page go once it is done: pdfminer's
        cache kept every page's fonts to the end of the file, each with its
        character map (Phister_DataProcessingTechEcon_2ed_1979-265-272's
        OCR fonts, 8.6 MB a page: 65 000 codes mapped one by one).  The
        outlines and family members noted for glyphs read by shape, and
        the tools of form XObjects, go with them (kept by id, an id freed
        may come back as another object's)."""
        self.rsrcmgr._cached_fonts.clear()
        forget_fonts()
        forget_forms()

    def warn(self, msg: str) -> None:
        """Record a warning (once) for the user."""
        if msg not in self.warnings:
            self.warnings.append(msg)

    def pages(self) -> list[Any]:
        return self._pages


# a path painted: S s f F f* B B* b b* as an operator (a whole token, not
# part of a name, number or hex string; a word inside a text string may
# match too, which only costs the full reading of the page)
_PAINT_RE = re.compile(rb"(?<![^\s\]\)>}])(?:S|s|f\*?|F|B\*?|b\*?)(?![^\s\[\(<{/%])")


def has_vector_graphics(page: Any) -> bool:
    """Does the page paint any path - in its content, in the Form XObjects
    of its resources (and theirs) or in the glyphs of its Type 3 fonts?
    A fast look at the decoded streams for a path-painting operator, before
    the page is drawn: most pages of a document hold only text (and
    images), and without a painted path there is no axis and no graph
    (2407.03385v3: 14 of its 28 pages are skipped, 7.7 s to 5.2 s).  A page whose streams
    cannot be read is drawn as usual."""
    try:
        streams = list(_streams(page.contents))
        seen = set()
        todo = [page.resources]
        while todo:
            res = resolve1(todo.pop())
            if not isinstance(res, dict) or id(res) in seen:
                continue
            seen.add(id(res))
            for xo in (resolve1(res.get("XObject")) or {}).values():
                xo = resolve1(xo)
                if isinstance(xo, PDFStream) and _name_value(xo.attrs.get("Subtype")) == "Form":
                    streams.append(xo)
                    todo.append(xo.attrs.get("Resources"))
            for font in (resolve1(res.get("Font")) or {}).values():
                font = resolve1(font)
                if isinstance(font, dict) and _name_value(font.get("Subtype")) == "Type3":
                    streams += [resolve1(cp) for cp in (resolve1(font.get("CharProcs")) or {}).values()]
                    todo.append(font.get("Resources"))
            for pat in (resolve1(res.get("Pattern")) or {}).values():
                pat = resolve1(pat)
                if isinstance(pat, PDFStream):
                    streams.append(pat)
                    todo.append(pat.attrs.get("Resources"))
        for st in streams:
            if isinstance(st, PDFStream):
                # (decoding drops the raw bytes, by which the interpreter
                # knows a form drawn again - 3832783.3834484-004: keep them)
                raw = st.rawdata
                data = st.get_data() or b""
                if st.rawdata is None:
                    st.rawdata = raw
                if _PAINT_RE.search(data):
                    return True
        return False
    except MemoryError:            # (running out is no fault of the file: memory.py)
        raise
    except Exception:
        return True


def _streams(contents: Any) -> Iterator[Any]:
    """The content streams of a page (pdfminer's page.contents)."""
    for c in contents or ():
        c = resolve1(c)
        if isinstance(c, PDFStream):
            yield c
        elif isinstance(c, list):
            yield from _streams(c)


def _name_value(v: Any) -> Any:
    """A PDF name as text."""
    v = resolve1(v)
    return getattr(v, "name", v)
