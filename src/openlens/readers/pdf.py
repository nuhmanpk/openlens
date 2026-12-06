from __future__ import annotations

from typing import List

from ..types import Page, Word
from .base import Reader


class PdfTextReader(Reader):
    """Words from a PDF's embedded text layer. Exact and free, when it exists."""

    name = "pdf"

    def read(self, page: Page) -> List[Word]:
        words = getattr(page, "text_words", None)
        if words is None:
            raise ValueError(f"page {page.index} has no PDF text layer; use reader='tesseract'")
        return list(words)
