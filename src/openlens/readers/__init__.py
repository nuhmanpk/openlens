"""Readers turn a page into evidence: words, optionally with boxes and confidence.

Built-in readers, by spec string:

``auto``            PDF text layer when the page has one, else Tesseract.
``pdf``             PDF text layer only. Exact, no OCR.
``tesseract``       Tesseract OCR (``pip install 'openlens[tesseract]'`` + the tesseract binary).
``doctr``           docTR detection + recognition (``pip install 'openlens[doctr]'``).
``hf:<model_id>``   Any Hugging Face OCR / vision-language model that loads with
                    ``AutoModelForImageTextToText``, or a preset name such as
                    ``hf:got-ocr2`` (``pip install 'openlens[hf]'``).
                    Text only, no boxes.

Pass a :class:`Reader` instance to use your own.
"""

from __future__ import annotations

from typing import Union

from .base import Reader
from .pdf import PdfTextReader
from .tesseract import TesseractReader


class AutoReader(Reader):
    """PDF text layer when the page has a usable one, otherwise OCR."""

    name = "auto"

    def __init__(self, ocr: Union[Reader, None] = None, min_words: int = 5, lang: str = "eng"):
        self._ocr = ocr
        self.lang = lang
        self.min_words = min_words
        self.pdf = PdfTextReader()
        self._used_ocr = False

    @property
    def ocr(self) -> Reader:
        # Built on first use, so PDFs with a text layer never need pytesseract.
        if self._ocr is None:
            self._ocr = TesseractReader(lang=self.lang)
        return self._ocr

    def read(self, page):
        words = getattr(page, "text_words", None) or []
        if len(words) >= self.min_words:
            return self.pdf.read(page)
        self._used_ocr = True
        return self.ocr.read(page)

    @property
    def can_reread(self) -> bool:  # type: ignore[override]
        return self._used_ocr and getattr(self.ocr, "can_reread", False)

    def read_region(self, page, bbox) -> str:
        return self.ocr.read_region(page, bbox)


def get_reader(spec: Union[str, Reader, None] = "auto", lang: str = "eng") -> Reader:
    if isinstance(spec, Reader):
        return spec
    spec = (spec or "auto").strip()
    if spec == "auto":
        return AutoReader(lang=lang)
    if spec == "pdf":
        return PdfTextReader()
    if spec == "tesseract":
        return TesseractReader(lang=lang)
    if spec == "doctr":
        from .doctr import DoctrReader

        return DoctrReader()
    if spec.startswith("hf:"):
        from .hf import HFReader

        return HFReader(spec[3:])
    raise ValueError(f"unknown reader {spec!r}; use auto, pdf, tesseract, doctr or hf:<model_id>")


__all__ = ["Reader", "AutoReader", "PdfTextReader", "TesseractReader", "get_reader"]
