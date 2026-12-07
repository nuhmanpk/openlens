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

    For PDFs the embedded text layer (if any) is read right away, with word boxes
    in the pixel space of the page rendered at ``dpi``. The page image itself is
    rendered lazily, the first time something needs pixels (OCR, zoom, overlays).
    ``pages`` is a list of 0-based page indices to keep.
    """
    from PIL import Image

    if isinstance(source, Image.Image):
        out = [_image_page(0, source, "image")]
    elif isinstance(source, (list, tuple)):
        out = [_image_page(i, im, "image") for i, im in enumerate(source)]
    else:
        data, name = read_source(source)
        if data[:5] == b"%PDF-":
            out = _load_pdf(data, name, dpi, pages)
            pages = None  # already filtered
        else:
            out = _load_image_bytes(data, name)
    if pages is not None:
        keep = set(pages)
        out = [p for p in out if p.index in keep]
    return out


def read_source(source) -> tuple:
    """``(bytes, name)`` for a path or raw bytes."""
    if isinstance(source, (bytes, bytearray)):
        return bytes(source), "bytes"
    p = Path(source).expanduser()
    if not p.exists():
        raise FileNotFoundError(f"no such file: {p}")
    return p.read_bytes(), str(p)


def _image_page(index: int, im: "Image.Image", source: str) -> Page:
    if im.mode != "RGB":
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
        r = pg.rect
        out.append(
            Page(
                index=idx,
                width=round(r.width * scale),
                height=round(r.height * scale),
                source=name,
                text_words=_pdf_words(pg, idx, scale),
                render=_renderer(doc, idx, scale),
            )
        )
    return out


def _renderer(doc, idx: int, scale: float):
    def render():
        import pymupdf as fitz
        from PIL import Image

        pix = doc.load_page(idx).get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
        return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)

    return render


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
