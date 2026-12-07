"""Public entry points."""

from __future__ import annotations

import time
from typing import List, Optional, Sequence, Union

from . import consensus
from .align import REWRITE_THRESHOLD, align
from .document import Source, load
from .readers import Reader
from .readers.hf import text_to_words
from .report import Report
from .text import join_hyphenated_words, split_ocr_merges, tokenize_output
from .types import Page, Span, Word


def verify(
    source: Optional[Source],
    text: Union[str, Sequence[str]],
    *,
    reader: Union[str, Reader] = "auto",
    witnesses: Optional[Sequence[consensus.WitnessLike]] = None,
    reference: Optional[Union[str, Sequence[str]]] = None,
    strict: bool = False,
    lang: str = "eng",
    pages: Optional[Sequence[int]] = None,
    markup: bool = True,
    rewrite_threshold: float = REWRITE_THRESHOLD,
    dpi: int = 200,
    recheck: bool = True,
) -> Report:
    """Check a model's transcription of a document against the document itself.

    Args:
        source: PDF or image path, bytes, PIL image or list of PIL images. May be
            ``None`` when ``reference`` text is given instead.
        text: The model output to check. One string for the whole document, or one
            string per page (aligned page by page, which is faster and more exact).
        reader: Where page evidence comes from: ``"auto"`` (PDF text layer, else
            RapidOCR, else Tesseract), ``"pdf"``, ``"tesseract"``, ``"doctr"``, ``"hf:<model>"``
            or a :class:`~openlens.readers.Reader`.
        witnesses: Other readings for cross-model checking. Each item is a
            transcript string, a list of per-page strings, a callable
            ``image -> str``, or a Hugging Face model (``"hf:<model_id>"`` or a
            preset like ``"got-ocr2"``).
        reference: Trusted text to check against instead of reading the source
            (for example, a known-good transcription). Skips the reader.
        strict: Treat every changed number, date, amount, ID, email or URL as
            unsupported instead of rewritten.
        markup: Ignore markdown and HTML markup in ``text``.
        recheck: Re-read the page region of each token the reader could not
            find, more closely (upscaled crop). Fixes OCR misses on small print.
    """
    if source is None and reference is None:
        raise ValueError("give a source document or reference text")
    t0 = time.perf_counter()
    if reference is not None:
        refs = [reference] if isinstance(reference, str) else list(reference)
        doc_pages: List[Page] = load(source, pages=pages, dpi=dpi) if source is not None else []
        if not doc_pages:
            doc_pages = [Page(index=i) for i in range(len(refs))]
        for i, (p, r) in enumerate(zip(doc_pages, refs)):
            p.words = split_ocr_merges(text_to_words(r, p.index, 1.0, "reference"))
        load_s = time.perf_counter() - t0
        return verify_pages(
            doc_pages[: len(refs)], text, reader=None, reader_name="reference", witnesses=witnesses,
            strict=strict, markup=markup, rewrite_threshold=rewrite_threshold, recheck=False,
            timings={"load": load_s},
        )
    from .doc import Doc

    doc = Doc(source, reader=reader, lang=lang, dpi=dpi, pages=pages)
    timings = {"load": time.perf_counter() - t0}
    t = time.perf_counter()
    for p in doc.pages:
        doc.index(p)
    timings["read"] = time.perf_counter() - t
    return verify_pages(
        doc.pages, text, reader=doc.reader, reader_name=doc._reader_name(doc.pages), witnesses=witnesses,
        strict=strict, markup=markup, rewrite_threshold=rewrite_threshold, recheck=recheck, timings=timings,
    )


def verify_pages(
    doc_pages: List[Page],
    text: Union[str, Sequence[str]],
    *,
    reader: Optional[Reader],
    reader_name: str,
    witnesses: Optional[Sequence[consensus.WitnessLike]] = None,
    strict: bool = False,
    markup: bool = True,
    rewrite_threshold: float = REWRITE_THRESHOLD,
    recheck: bool = True,
    timings: Optional[dict] = None,
) -> Report:
    """Check ``text`` against pages whose ``words`` are already read."""
    t0 = time.perf_counter()
    timings = dict(timings or {})
    page_words = [p.words for p in doc_pages]

    # --- align ------------------------------------------------------------
    t = time.perf_counter()
    per_page = not isinstance(text, str)
    texts = list(text) if per_page else [text]
    if per_page and len(texts) != len(page_words):
        raise ValueError(f"got {len(texts)} page texts for {len(page_words)} pages")

    full_text, offsets = _join(texts)
    spans: List[Span] = []
    all_tokens = []
    if per_page:
        for k, (txt, ws) in enumerate(zip(texts, page_words)):
            toks = _shift(tokenize_output(txt, markup=markup), offsets[k])
            all_tokens.append(toks)
            spans.extend(align(toks, join_hyphenated_words(ws), strict=strict, rewrite_threshold=rewrite_threshold))
    else:
        toks = tokenize_output(full_text, markup=markup)
        all_tokens.append(toks)
        words: List[Word] = [w for ws in page_words for w in ws]
        spans = align(toks, join_hyphenated_words(words), strict=strict, rewrite_threshold=rewrite_threshold)
    timings["align"] = time.perf_counter() - t

    if recheck and reader is not None:
        from .recheck import recheck as _recheck

        t = time.perf_counter()
        _recheck(spans, doc_pages, reader)
        timings["recheck"] = time.perf_counter() - t

    # --- witnesses --------------------------------------------------------
    names: List[str] = []
    if witnesses:
        t = time.perf_counter()
        votes = []
        for w in witnesses:
            w = consensus.make_witness(w)
            names.append(_witness_name(w))
            wt = consensus.witness_texts(w, doc_pages)
            vote = {}
            if per_page and len(wt) == len(all_tokens):
                for toks, tr in zip(all_tokens, wt):
                    vote.update(consensus.support_for(toks, tr))
            else:
                vote = consensus.support_for([x for toks in all_tokens for x in toks], "\n".join(wt))
            votes.append(vote)
        consensus.apply(spans, votes)
        timings["witnesses"] = time.perf_counter() - t

    timings["total"] = sum(v for k, v in timings.items() if k != "total")
    return Report(
        text=full_text,
        spans=spans,
        pages=doc_pages,
        reader=reader_name,
        witnesses=names,
        timings=timings,
    )


def verify_text(text: str, reference: str, *, strict: bool = False, markup: bool = True) -> Report:
    """Compare model output with a trusted reference text. No images, no OCR."""
    return verify(None, text, reference=reference, strict=strict, markup=markup)


def _join(texts: List[str]):
    offsets, parts, pos = [], [], 0
    for i, t in enumerate(texts):
        if i:
            parts.append("\n\n")
            pos += 2
        offsets.append(pos)
        parts.append(t)
        pos += len(t)
    return "".join(parts), offsets


def _shift(tokens, by: int):
    if by:
        for t in tokens:
            t.start += by
            t.end += by
    return tokens


def _witness_name(w) -> str:
    if isinstance(w, str):
        return "transcript"
    model = getattr(w, "model_id", None)
    if model:
        return model
    return getattr(w, "__name__", type(w).__name__)
