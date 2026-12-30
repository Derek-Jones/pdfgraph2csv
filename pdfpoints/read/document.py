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
import os
import re
import zlib
from collections.abc import Iterator, Mapping
from typing import Any

import pikepdf
from pdfminer.pdfdocument import PDFDocument
from pdfminer.pdfinterp import PDFResourceManager
from pdfminer.pdfpage import PDFPage
from pdfminer.pdfparser import PDFParser
from pdfminer.pdftypes import PDFStream, resolve1

from .. import scope
from ..producers.recorded import document_record
from ..untrusted import tolerate
from .code_map import CodeMap, pack_codes
from .images import PNG_PREDICTORS
from .page_cache import cache_dir as page_cache_dir

# pdfminer reports every oddity of a file through logging; the program
# reports what matters itself
logging.getLogger("pdfminer").setLevel(logging.CRITICAL)
# (and fontTools: "too much 'glyf' table data" of fonts it then reads well)
logging.getLogger("fontTools").setLevel(logging.ERROR)

_FORM_DEPTH = 8   # forms drawn inside forms followed 8 deep (Document.operator_pairs)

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


_PREDICTOR_BITS = 8    # a predictor's pixels have 8 bits unless it says so (the PDF reference, 7.4.4.4)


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


def _mend_predictor(obj: Any) -> None:
    """Give an image's /DecodeParms the bits of its pixels where they are
    left out and its rows are as long as those bits make them: matplotlib
    writes a picture of 16 colours or fewer (a small heat map) with 1, 2 or
    4 bits a pixel and leaves the predictor at its default of 8, and each
    row is read further off (pdf-stress seed 25's 8228f1089cda, 317 x 265
    pixels of 4 bits: slanted cells)."""
    parms = obj.get("/DecodeParms")
    try:
        if not isinstance(parms, pikepdf.Dictionary) or "/BitsPerComponent" in parms or int(parms.get("/Predictor", 1)) < PNG_PREDICTORS:
            return
        bits, w, h = (int(obj.get(k, 0)) for k in ("/BitsPerComponent", "/Width", "/Height"))
        if 0 < bits < _PREDICTOR_BITS and int(parms.get("/Colors", 1)) == 1 and \
                len(zlib.decompress(obj.read_raw_bytes())) == ((w * bits + 7) // 8 + 1) * h:
            parms["/BitsPerComponent"] = bits
    except (TypeError, ValueError, zlib.error, pikepdf.PdfError):
        return


class Document:
    """A PDF file, ready for interpretation: `pages()` lists its pages
    (pdfminer PDFPage objects), `rsrcmgr` caches the fonts of the page
    being read (forget_page lets them go) and `warnings` collects problems
    worth telling the user about."""

    def __init__(self, data: bytes, password: bytes = b"") -> None:
        scope.forget_document()       # (nothing of an earlier document stays: scope.py)
        if not data.startswith(b"%PDF") and b"%PDF" not in data[:1024]:
            raise ValueError("not a PDF file")
        self.warnings: list[str] = []
        # (the file's identity, for the cache of drawn pages: page_cache.py;
        # and of the text and graph stages: stages/stage_cache.py)
        self.digest = hashlib.sha256(data).hexdigest() \
            if page_cache_dir() or os.environ.get("PDFPOINTS_STAGE_CACHE") else None
        pdf = self._open(data, password)
        self.tool, self.source = document_record(pdf)
        self.fonts = self._fonts(pdf)
        self._empty_corrupt_streams(pdf)
        buf = io.BytesIO()
        try:
            pdf.save(buf, encryption=False)           # decrypted, repaired
        except pikepdf.PdfError as e:
            raise ValueError(f"the file is damaged beyond repair ({_reason(e)})") from None
        buf.seek(0)
        self._repaired = buf               # (operator_pairs reopens it, for the producer guess)
        self.rsrcmgr = _Fonts(caching=True)
        self._pages = list(PDFPage.create_pages(PDFDocument(PDFParser(buf))))
        if not self._pages:
            raise ValueError("no pages found (damaged file?)")

    @staticmethod
    def _fonts(pdf: Any) -> list[tuple[str, str]]:
        """(name, type) of the fonts of every page's resources: the base font
        less a subset's prefix ("ABCDEF+"), the font's subtype - two of the
        fingerprint features pdf-habits.sh measures (producers/fingerprint.py)."""
        out = set()
        for page in pdf.pages:
            try:
                # (items: a pikepdf 9 dictionary, the newest for Python 3.9, has no values)
                for _, font in page.Resources.get("/Font", {}).items():  # noqa: PERF102
                    base = str(font.get("/BaseFont", ""))
                    out.add((re.sub(r"^/([A-Z]{6}\+)?", "", base), str(font.get("/Subtype", ""))[1:]))
            except Exception as fault:  # noqa: BLE001 - malformed PDF data can raise anything
                tolerate(fault, "read.document.Document._fonts")
                continue
        return sorted(out)

    def operator_pairs(self, pno: int) -> dict[str, int]:
        """How often each pair of consecutive operators ("re f") is drawn on
        page `pno` (from 1), forms included, each stream counted on its own
        - pdf-habits.sh's fingerprint feature (producers/fingerprint.py);
        empty when the page cannot be read again."""
        out: dict[str, int] = {}
        try:
            pdf = pikepdf.open(io.BytesIO(self._repaired.getbuffer()))
        except Exception as fault:  # noqa: BLE001 - malformed PDF data can raise anything
            tolerate(fault, "read.document.Document.operator_pairs")
            return out
        seen: set[tuple[int, int]] = set()

        def walk(obj: Any, resources: Any, depth: int) -> None:
            prev = None
            for item in pikepdf.parse_content_stream(obj):
                op = str(item.operator)
                if prev is not None:
                    key = prev + " " + op
                    out[key] = out.get(key, 0) + 1
                prev = op
                if op == "Do" and depth < _FORM_DEPTH and item.operands:
                    xo = (resources.get("/XObject") or {}).get(str(item.operands[0])) if resources is not None else None
                    if xo is not None and xo.get("/Subtype") == "/Form" and xo.objgen not in seen:
                        seen.add(xo.objgen)
                        walk(xo, xo.get("/Resources") or resources, depth + 1)
        try:
            page = pdf.pages[pno - 1]
            walk(page, page.get("/Resources"), 0)
        except Exception as fault:  # noqa: BLE001 - malformed PDF data can raise anything
            tolerate(fault, "read.document.Document.operator_pairs")
        finally:
            pdf.close()
        return out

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
            raise ValueError(f"the file is damaged beyond repair ({_reason(e)})") from None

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
                predicted = names in (["/FlateDecode"], ["/Fl"]) and _predicted_image(obj)
                if predicted:
                    _mend_predictor(obj)
                data = obj.read_bytes()
                if predicted:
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
                self.warn("a corrupt {} stream was skipped ({})".format(
                    "/".join(n.lstrip("/") for n in names), reason))
                obj.write(b"")

    def forget_page(self) -> None:
        """Let the fonts read for a page go once it is done: pdfminer's
        cache kept every page's fonts to the end of the file, each with its
        character map (Phister_DataProcessingTechEcon_2ed_1979-265-272's
        OCR fonts, 8.6 MB a page: 65 000 codes mapped one by one).  The
        outlines and family members noted for glyphs read by shape, and
        the tools of form XObjects, go with them (kept by id, an id freed
        may come back as another object's)."""
        # (small fonts stay for the pages after: a book's few fonts were
        # read again on every page - cbook1_2's 1600 pages, 11 500 fonts
        # made; a font with a large map goes, and at most _KEEP_FONTS stay)
        cache = self.rsrcmgr._cached_fonts
        kept = {k: f for k, f in cache.items() if _font_codes(f) <= _KEEP_FONT_CODES}
        cache.clear()
        if len(kept) <= _KEEP_FONTS:
            cache.update(kept)
        scope.forget_page()

    def warn(self, msg: str) -> None:
        """Record a warning (once) for the user."""
        if msg not in self.warnings:
            self.warnings.append(msg)

    def pages(self) -> list[PDFPage]:
        return self._pages


class _Fonts(PDFResourceManager):
    """pdfminer's keeper of fonts, their large code maps packed."""

    def get_font(self, objid: Any, spec: Mapping[str, Any]) -> Any:
        font = super().get_font(objid, spec)
        pack_codes(font)
        return font


_KEEP_FONTS = 64          # cbook1_2: up to 64 fonts kept from page to page
_KEEP_FONT_CODES = 4096   # each mapping up to 4096 codes (Phister_DataProcessingTechEcon_2ed_1979-265-272's 65 000 go)


def _font_codes(font: Any) -> int:
    """How many codes a pdfminer font maps (its widths, its CMap's and its
    ToUnicode map's entries, nested maps counted whole): its size, roughly.
    Counted once and kept on the font."""
    got = getattr(font, "_pdfpoints_codes", None)
    if got is not None:
        return int(got)

    def count(d: Any) -> int:
        if not isinstance(d, Mapping):
            return 0
        if isinstance(d, CodeMap):
            return len(d)
        return sum(count(v) if isinstance(v, dict) else 1 for v in d.values())  # whole numbers
    n = count(getattr(font, "widths", None))
    n += count(getattr(getattr(font, "cmap", None), "code2cid", None))
    n += count(getattr(getattr(font, "unicode_map", None), "cid2unichr", None))
    try:
        font._pdfpoints_codes = n
    except AttributeError:          # (an object that takes no attributes)
        pass
    return n


# a path painted: S s f F f* B B* b b* as an operator (a whole token, not
# part of a name, number or hex string; a word inside a text string may
# match too, which only costs the full reading of the page)
_PAINT_RE = re.compile(rb"(?<![^\s\]\)>}])(?:S|s|f\*?|F|B\*?|b\*?)(?![^\s\[\(<{/%])")


def has_vector_graphics(page: PDFPage) -> bool:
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
        todo: list[Any] = [page.resources]          # (resource dictionaries, unresolved)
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
                data = st.get_data()
                if st.rawdata is None:
                    st.rawdata = raw
                if _PAINT_RE.search(data):
                    return True
        return False
    except Exception as fault:  # noqa: BLE001 - malformed PDF data can raise anything
        tolerate(fault, "read.document.has_vector_graphics")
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
