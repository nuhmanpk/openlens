"""openlens: grounded document vision for AI agents.

Read PDFs and images exactly, find where things are, and check what an agent
(or a vision model) says about a document against the page itself. Every
answer points to a page, a line id and a box.

    >>> import openlens
    >>> doc = openlens.open("invoice.pdf")
    >>> print(doc.read())                                   # [p1:l4] Total due: $3,750.00
    >>> doc.check_fields({"total": "$3,570.00"}).verdict    # 'fix': page says $3,750.00
    >>> doc.ground("The invoice total is $3,750.").cited()  # answer with [p1:l4] citations
    >>> openlens.verify("invoice.pdf", vlm_markdown).score  # word-level transcription check
"""

from . import tools
from .api import verify, verify_text
from .diff import DiffReport, diff
from .doc import Doc, Zoom, open
from .search import SearchResult, search
from .evidence import Line, Match, Reading
from .fields import FieldResult, FieldsReport
from .ground import Claim, GroundReport, QuoteResult, QuotesReport
from .report import Report
from .types import Label, Span, Word


def __getattr__(name):
    # Resolved lazily: importlib.metadata alone costs ~100 ms at import time.
    if name == "__version__":
        try:
            from importlib.metadata import version

            return version("openlens")
        except Exception:  # pragma: no cover - running from a source tree
            return "0.0.0+local"
    raise AttributeError(f"module 'openlens' has no attribute {name!r}")


__all__ = [
    "open",
    "tools",
    "search",
    "SearchResult",
    "diff",
    "DiffReport",
    "Doc",
    "Zoom",
    "Line",
    "Match",
    "Reading",
    "FieldResult",
    "FieldsReport",
    "Claim",
    "GroundReport",
    "QuoteResult",
    "QuotesReport",
    "verify",
    "verify_text",
    "Report",
    "Label",
    "Span",
    "Word",
    "__version__",
]
