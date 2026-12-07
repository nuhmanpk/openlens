"""``Doc``: a document opened once, read lazily, and queried many times.

    >>> doc = openlens.open("invoice.pdf")
    >>> print(doc.read())                         # page text with citable line ids
    >>> doc.find("Total due")                     # where is it? page, line, bbox
    >>> doc.check_fields({"total": "$3,750.00"})  # is what I extracted on the page?
    >>> doc.ground("The total is $3,570.")        # are the facts in my answer on the page?
    >>> doc.check(vlm_transcription)              # word-level check of a full transcription
    >>> doc.zoom(page=1, line="p1:l3")            # crop + re-read for a closer look
"""

from __future__ import annotations

import hashlib
import os
from collections import OrderedDict
from pathlib import Path
from typing import Dict, List, Mapping, Optional, Sequence, Union

from .document import Source, load, read_source
from .evidence import Line, Match, PageIndex, Reading, box, parse_line_id, search
from .readers import Reader, get_reader
from .text import split_ocr_merges, union_bbox
from .types import BBox, Page, Word

PageSel = Union[int, Sequence[int], None]

#: Documents kept open by :func:`open` (keyed by file identity and reader settings).
CACHE_SIZE = 8
_CACHE: "OrderedDict[tuple, Doc]" = OrderedDict()


def open(  # noqa: A001 - mirrors PIL.Image.open / pymupdf.open
    source: Source,
    *,
    reader: Union[str, Reader] = "auto",
    lang: str = "eng",
    dpi: int = 200,
    cache: bool = True,
) -> "Doc":
    """Open a PDF or image for reading, searching and checking.

    Nothing is OCR'd until a page is needed. Opening the same unchanged file
    again with the same settings returns the cached :class:`Doc`.
    """
    key = _cache_key(source, reader, lang, dpi) if cache else None
    if key is not None and key in _CACHE:
        _CACHE.move_to_end(key)
        return _CACHE[key]
    doc = Doc(source, reader=reader, lang=lang, dpi=dpi)
    if key is not None:
        _CACHE[key] = doc
        while len(_CACHE) > CACHE_SIZE:
            _CACHE.popitem(last=False)
    return doc


def _cache_key(source, reader, lang, dpi):
    if not isinstance(reader, str):
        return None
    if isinstance(source, (bytes, bytearray)):
        ident = ("bytes", hashlib.sha1(source).hexdigest())
    elif isinstance(source, (str, Path)):
        p = Path(source).expanduser()
        try:
            st = p.stat()
        except OSError:
            return None
        ident = ("file", str(p.resolve()), st.st_mtime_ns, st.st_size)
    else:
        return None
    return ident + (reader, lang, dpi)


def _pages(sel: PageSel, n_max: int) -> Optional[List[int]]:
    """1-based page selection -> 0-based indices."""
    if sel is None:
        return None
    if isinstance(sel, int):
        sel = [sel]
    out = []
    for p in sel:
        p = int(p)
        if p < 1:
            raise ValueError(f"pages are 1-based; got {p}")
        out.append(p - 1)
    return out


class Doc:
    """A document and its page evidence. Pages are numbered from 1 in every argument
    and output; :attr:`Page.index` and :attr:`Span.page` are the 0-based internals."""

    def __init__(
        self,
        source: Source,
        *,
        reader: Union[str, Reader] = "auto",
        lang: str = "eng",
        dpi: int = 200,
        pages: Optional[Sequence[int]] = None,
    ):
        if isinstance(source, (str, Path)):
            data, self.name = read_source(source)
            src = data
        else:
            src, self.name = source, "bytes" if isinstance(source, (bytes, bytearray)) else "image"
        self.pages: List[Page] = load(src, pages=pages, dpi=dpi)
        self._by_index: Dict[int, Page] = {p.index: p for p in self.pages}
        self.reader_spec = reader
        self.lang = lang
        self.dpi = dpi
        self._reader: Optional[Reader] = None
        self._index: Dict[int, PageIndex] = {}
        self._source: Dict[int, str] = {}

    # --- evidence -----------------------------------------------------------

    @property
    def reader(self) -> Reader:
        if self._reader is None:
            self._reader = get_reader(self.reader_spec, lang=self.lang)
        return self._reader

    @property
    def page_count(self) -> int:
        return len(self.pages)

    def page(self, number: int) -> Page:
        """Page by 1-based number."""
        try:
            return self._by_index[number - 1]
        except KeyError:
            raise ValueError(f"no page {number}; document has pages {self.page_numbers}") from None

    @property
    def page_numbers(self) -> List[int]:
        return [p.index + 1 for p in self.pages]

    def _select(self, pages: PageSel) -> List[Page]:
        idx = _pages(pages, len(self.pages))
        if idx is None:
            return list(self.pages)
        missing = [i + 1 for i in idx if i not in self._by_index]
        if missing:
            raise ValueError(f"no page {missing[0]}; document has pages {self.page_numbers}")
        return [self._by_index[i] for i in idx]

    def index(self, page: Page) -> PageIndex:
        """Words and lines of a page, read on first use."""
        ix = self._index.get(page.index)
        if ix is None:
            rd = self.reader
            src = rd.source_for(page) if hasattr(rd, "source_for") else getattr(rd, "name", "reader")
            words = split_ocr_merges(rd.read(page))
            page.words = words
            ix = self._index[page.index] = PageIndex(page.index, words)
            self._source[page.index] = src
        return ix

    def words(self, pages: PageSel = None) -> List[Word]:
        return [w for p in self._select(pages) for w in self.index(p).words]

    def lines(self, pages: PageSel = None) -> List[Line]:
        return [ln for p in self._select(pages) for ln in self.index(p).lines]

    def line(self, line_id: str) -> Line:
        """Resolve a citation such as ``"p1:l4"``."""
        pi, li = parse_line_id(line_id)
        ix = self.index(self.page(pi + 1))
        if not 0 <= li < len(ix.lines):
            raise ValueError(f"no line {line_id}; page {pi + 1} has {len(ix.lines)} lines")
        return ix.lines[li]

    # --- read / find ----------------------------------------------------------

    def read(self, pages: PageSel = None, *, max_chars: Optional[int] = None) -> Reading:
        """Page text, line by line, each line with a citable id and a box.

        ``str(doc.read())`` is compact text for a prompt (``[p1:l4] Total due: $3,750.00``);
        ``.to_dict()`` has the boxes. ``max_chars`` stops early on big documents.
        """
        out, used, truncated = [], 0, False
        for p in self._select(pages):
            ix = self.index(p)
            lines = []
            for ln in ix.lines:
                if max_chars is not None and used + len(ln.text) > max_chars:
                    truncated = True
                    break
                used += len(ln.text) + 1
                lines.append(ln.to_dict())
            out.append(
                {
                    "page": p.index + 1,
                    "source": self._source.get(p.index, ""),
                    "width": int(p.width),
                    "height": int(p.height),
                    "lines": lines,
                }
            )
            if truncated:
                break
        return Reading(out, truncated)

    @property
    def text(self) -> str:
        """All page text, without line ids."""
        return self.read().plain

    def find(self, query: str, *, k: int = 5, min_score: float = 0.6, pages: PageSel = None) -> List[Match]:
        """Where does ``query`` appear? Best matches first, each with page, line and box.

        Tolerates OCR noise, line breaks, case and punctuation, but a match that differs
        in a number, date or ID has ``critical_mismatch=True`` and ``exact=False``.
        """
        return search([self.index(p) for p in self._select(pages)], query, k=k, min_score=min_score)

    # --- checks ---------------------------------------------------------------

    def check_fields(self, fields: Mapping, *, pages: PageSel = None):
        """Check extracted key/value pairs against the page. See :mod:`openlens.fields`."""
        from .fields import check_fields

        return check_fields(self, fields, pages=pages)

    def check_quotes(self, quotes: Union[str, Sequence[str]], *, pages: PageSel = None):
        """Check that each quote is on the page, word for word. See :mod:`openlens.ground`."""
        from .ground import check_quotes

        return check_quotes(self, [quotes] if isinstance(quotes, str) else list(quotes), pages=pages)

    def ground(self, answer: str, *, pages: PageSel = None):
        """Check the facts in a free-text answer (numbers, dates, amounts, IDs, emails,
        URLs and quoted text) against the page. See :mod:`openlens.ground`."""
        from .ground import ground

        return ground(self, answer, pages=pages)

    def check(self, text: Union[str, Sequence[str]], *, pages: PageSel = None, **kwargs):
        """Word-level check of a full transcription (markdown/HTML ok). Returns a
        :class:`~openlens.Report`. ``text`` may be one string, or one per page."""
        from .api import verify_pages

        sel = self._select(pages)
        for p in sel:
            self.index(p)
        return verify_pages(sel, text, reader=self.reader, reader_name=self._reader_name(sel), **kwargs)

    def _reader_name(self, sel: List[Page]) -> str:
        names = sorted({self._source.get(p.index, "") for p in sel} - {""})
        return "+".join(names) or getattr(self.reader, "name", "reader")

    # --- look closer ----------------------------------------------------------

    def zoom(
        self,
        page: Optional[int] = None,
        bbox: Optional[Sequence[float]] = None,
        *,
        line: Optional[str] = None,
        query: Optional[str] = None,
        scale: float = 2.0,
        pad: int = 12,
        reread: bool = True,
    ) -> "Zoom":
        """Crop a region, upscale it, and re-read it.

        Give a ``bbox`` (pixels, with ``page``), a ``line`` id, or a ``query`` to
        zoom on its best match. Without any of them, the whole ``page``.
        """
        if line:
            ln = self.line(line)
            page, bbox = ln.page + 1, ln.bbox
        elif query:
            hits = self.find(query, k=1, min_score=0.5, pages=page)
            if not hits:
                raise ValueError(f"{query!r} not found")
            page, bbox = hits[0].page + 1, hits[0].bbox
        if page is None:
            if len(self.pages) != 1:
                raise ValueError("give page=, line= or query=")
            page = self.pages[0].index + 1
        pg = self.page(page)
        if pg.image is None:
            raise ValueError(f"page {page} has no image")
        W, H = pg.image.size
        if bbox is None:
            region = (0.0, 0.0, float(W), float(H))
        else:
            x0, y0, x1, y1 = (float(v) for v in bbox)
            region = (max(0.0, x0 - pad), max(0.0, y0 - pad), min(float(W), x1 + pad), min(float(H), y1 + pad))
        crop = pg.image.crop(tuple(int(round(v)) for v in region))
        if scale and scale != 1:
            from PIL import Image

            crop = crop.resize((max(1, int(crop.width * scale)), max(1, int(crop.height * scale))), Image.LANCZOS)
        ix = self.index(pg)
        inside = [w for w in ix.words if w.bbox and _center_in(w.bbox, region)]
        text = _lines_text(inside)
        reread_text = None
        source = self._source.get(pg.index, "")
        if reread and bbox is not None and source != "pdf" and getattr(self.reader, "can_reread", False):
            try:
                reread_text = self.reader.read_region(pg, region)
            except Exception:  # pragma: no cover
                reread_text = None
        return Zoom(image=crop, page=page, bbox=region, text=text, reread=reread_text, source=source)

    def detect(self, labels: Union[str, Sequence[str]], *, pages: PageSel = None, threshold: float = 0.2, detector=None):
        """Find objects by name (open vocabulary), with boxes. Needs ``openlens[detect]``
        or your own ``detector``. See :mod:`openlens.detect`."""
        from .detect import detect

        return detect(self, [labels] if isinstance(labels, str) else list(labels), pages=pages, threshold=threshold, detector=detector)

    def overlay(self, page: int, boxes: Sequence, *, color: str = "#F43F5E"):
        """The page image with ``boxes`` (bboxes, Matches, or results with ``bbox``) drawn on it."""
        from PIL import ImageDraw

        im = self.page(page).image.convert("RGB").copy()
        d = ImageDraw.Draw(im)
        for b in boxes:
            bb = getattr(b, "bbox", b)
            if bb:
                d.rectangle([float(v) for v in bb], outline=color, width=3)
        return im

    def __repr__(self) -> str:
        return f"<Doc {os.path.basename(self.name)} pages={len(self.pages)} reader={self.reader_spec!r}>"


class Zoom:
    """A closer look at a region: the upscaled crop, and what is written there."""

    def __init__(self, image, page: int, bbox: BBox, text: str, reread: Optional[str], source: str):
        self.image = image
        self.page = page
        self.bbox = bbox
        self.text = text
        """Evidence words inside the region, line by line."""
        self.reread = reread
        """A fresh OCR read of just this region, upscaled (scanned pages only)."""
        self.source = source

    def to_dict(self) -> dict:
        d = {"page": self.page, "bbox": box(self.bbox), "text": self.text, "source": self.source}
        if self.reread is not None:
            d["reread"] = self.reread
        return d

    def png(self) -> bytes:
        import io

        buf = io.BytesIO()
        self.image.save(buf, format="PNG")
        return buf.getvalue()

    def __repr__(self) -> str:
        return f"<Zoom page={self.page} bbox={box(self.bbox)} text={self.text[:40]!r}>"


def _center_in(b: BBox, r: BBox) -> bool:
    cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
    return r[0] <= cx <= r[2] and r[1] <= cy <= r[3]


def _lines_text(words: List[Word]) -> str:
    out, last = [], None
    for w in words:
        if last is not None and w.line != last:
            out.append("\n")
        elif out:
            out.append(" ")
        out.append(w.text)
        last = w.line
    return "".join(out)
