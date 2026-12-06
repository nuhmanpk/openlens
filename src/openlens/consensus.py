"""Check with other models ("witnesses").

Each witness is another reading of the same page: a Hugging Face model run
locally, any callable ``image -> text`` (wrap your API client here), or a
transcript you already have. For every token of the model output, ``support``
is the share of witnesses that wrote the same thing.

Disagreement between independent models is a strong error signal (Consensus
Entropy, arXiv 2504.11101). Agreement is weaker evidence, because models share
biases, autocorrection in particular. So witnesses are used conservatively:

* they never overturn an exact match with the page;
* they flag faithful-looking tokens that most witnesses dispute;
* they rescue a token the reader disputes only when the reader was unsure
  (low confidence, or saw nothing there) *and* most witnesses agree.
"""

from __future__ import annotations

from typing import Callable, List, Sequence, Union

from .align import align
from .readers.hf import HFTranscriber, text_to_words
from .types import FAITHFUL, Label, Page, Span, Token

WitnessLike = Union[str, Sequence[str], Callable[[object], str], HFTranscriber]

#: Share of witnesses that must agree before they can rescue a token.
RESCUE_SUPPORT = 2 / 3
#: Reader confidence below which witnesses may overrule it.
RESCUE_MAX_CONF = 0.6
#: Support below which a faithful token is marked as disputed.
DISPUTE_SUPPORT = 1 / 3


def _is_model_spec(s: str) -> bool:
    from .readers.hf import PRESETS

    return s.startswith("hf:") or s in PRESETS


def make_witness(w: WitnessLike) -> WitnessLike:
    """Turn ``"hf:<model>"`` or a preset name into a transcriber; leave others as is."""
    if isinstance(w, str) and _is_model_spec(w):
        return HFTranscriber(w[3:] if w.startswith("hf:") else w)
    return w


def witness_texts(w: WitnessLike, pages: List[Page]) -> List[str]:
    """One transcript per page, or a single transcript for the whole document (len 1)."""
    if isinstance(w, str):
        return [w]
    if callable(w):
        return [w(p.image) for p in pages]
    w = list(w)
    if len(w) != len(pages):
        raise ValueError(f"witness has {len(w)} transcripts for {len(pages)} pages")
    return w


def support_for(cand: Sequence[Token], transcript: str) -> dict:
    """Map candidate token start offset -> True if this witness agrees with it."""
    ref = text_to_words(transcript, page=0, conf=1.0, source="witness")
    agree = {}
    for s in align(cand, ref):
        if s.label is Label.OMITTED:
            continue
        agree[s.start] = s.label in FAITHFUL
    return agree


def apply(spans: List[Span], votes: List[dict]) -> None:
    """Attach witness support to spans and adjust labels (in place)."""
    if not votes:
        return
    n = len(votes)
    for s in spans:
        if s.label is Label.OMITTED:
            continue
        k = sum(1 for v in votes if v.get(s.start, False))
        s.support = k / n
        if s.label in FAITHFUL:
            if s.label is Label.NORMALIZED and n >= 2 and s.support < DISPUTE_SUPPORT:
                s.reason = (s.reason + ",witnesses_disagree").strip(",")
            continue
        if s.reason == "critical_mismatch":
            continue  # numbers must match the page; witnesses can't vouch for them
        unsure = s.reason == "no_evidence" or s.reader_conf < RESCUE_MAX_CONF
        if unsure and n >= 2 and s.support >= RESCUE_SUPPORT:
            s.label = Label.NORMALIZED
            s.reason = "consensus_rescue"
