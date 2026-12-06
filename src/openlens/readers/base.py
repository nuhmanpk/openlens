from __future__ import annotations

from typing import List

from ..types import Page, Word


class Reader:
    """Base class. Subclasses implement :meth:`read`."""

    name = "reader"

    def read(self, page: Page) -> List[Word]:
        raise NotImplementedError

    #: Whether :meth:`read_region` is implemented (used for targeted re-reads).
    can_reread = False

    def read_region(self, page: Page, bbox) -> str:
        """Re-read a small region of the page more carefully. Returns its text."""
        raise NotImplementedError

    def __repr__(self) -> str:
        return f"<{type(self).__name__} {self.name}>"
