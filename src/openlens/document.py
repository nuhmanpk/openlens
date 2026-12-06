"""Load images and PDFs into pages."""

from __future__ import annotations

import io
from pathlib import Path
from typing import TYPE_CHECKING, List, Optional, Sequence, Union

from .types import Page, Word

if TYPE_CHECKING:  # pragma: no cover
    from PIL import Image

Source = Union[str, Path, bytes, "Image.Image", Sequence["Image.Image"]]

PDF_DPI = 200


def load(source: Source, pages: Optional[Sequence[int]] = None, dpi: int = PDF_DPI) -> List[Page]:
    """Load a PDF, image file, PIL image, raw bytes or list of PIL images.

    For PDFs each page is rendered at ``dpi`` and its embedded text layer (if any)
    is kept, with word boxes scaled to the rendered image's pixel space.
    """
    from PIL import Image
    if isinstance(source, Image.Image):
        out = [_image_page(0, source, "image")]
    elif isinstance(source, (list, tuple)):
        out = [_image_page(i, im, "image") for i, im in enumerate(source)]
    else:
        if isinstance(source, bytes):
            data, name = source, "bytes"
        else:
            p = Path(source)
            data, name = p.read_bytes(), str(p)
        if data[:5] == b"%PDF-":
            out = _load_pdf(data, name, dpi, pages)
            pages = None  # already filtered
        else:
            out = _load_image_bytes(data, name)
    if pages is not None:
        keep = set(pages)
        out = [p for p in out if p.index in keep]
    return out


def _image_page(index: int, im: Image.Image, source: str) -> Page:
    im = im.convert("RGB")
    return Page(index=index, image=im, width=im.width, height=im.height, source=source)


def _load_image_bytes(data: bytes, name: str) -> List[Page]:
    from PIL import Image

    im = Image.open(io.BytesIO(data))
    out = []
    i = 0
    while True:  # multi-frame TIFF
        out.append(_image_page(i, im.copy(), name))
        i += 1
        try:
            im.seek(i)
        except EOFError:
            break
    return out


def _load_pdf(data: bytes, name: str, dpi: int, pages: Optional[Sequence[int]]) -> List[Page]:
    try:
        import pymupdf as fitz
    except ImportError as e:  # pragma: no cover
        raise ImportError("PDF support needs PyMuPDF: pip install 'openlens[pdf]'") from e

    doc = fitz.open(stream=data, filetype="pdf")
    wanted = range(doc.page_count) if pages is None else [p for p in pages if 0 <= p < doc.page_count]
    scale = dpi / 72.0
    out: List[Page] = []
    for idx in wanted:
        pg = doc.load_page(idx)
        from PIL import Image

        pix = pg.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
        im = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        page = Page(index=idx, image=im, width=im.width, height=im.height, source=name)
        page.text_words = _pdf_words(pg, idx, scale)  # type: ignore[attr-defined]
        out.append(page)
    return out


def _pdf_words(pg, idx: int, scale: float) -> List[Word]:
    words = []
    # (x0, y0, x1, y1, text, block, line, word_no)
    for x0, y0, x1, y1, text, block, line, _ in pg.get_text("words", sort=True):
        if not text.strip():
            continue
        words.append(
            Word(
                text=text,
                bbox=(x0 * scale, y0 * scale, x1 * scale, y1 * scale),
                conf=1.0,
                page=idx,
                line=block * 10_000 + line,
                source="pdf",
            )
        )
    return words
