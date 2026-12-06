"""openlens: catch what vision models make up when they read documents.

    >>> import openlens
    >>> report = openlens.verify("invoice.pdf", vlm_output)
    >>> report.score, report.issues
"""

from .api import verify, verify_text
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

__all__ = ["verify", "verify_text", "Report", "Label", "Span", "Word", "__version__"]
