"""Command line: ``openlens verify`` and ``openlens transcribe``."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path


def _read_text(arg: str) -> str:
    if arg == "-":
        return sys.stdin.read()
    p = Path(arg)
    return p.read_text(encoding="utf-8") if p.exists() else arg


def _cmd_verify(a: argparse.Namespace) -> int:
    from . import verify

    text = _read_text(a.text)
    pages = [int(x) - 1 for x in a.pages.split(",")] if a.pages else None
    from .consensus import _is_model_spec

    witnesses = []
    for w in a.witness or []:
        p = Path(w)
        if p.exists():
            witnesses.append(p.read_text(encoding="utf-8"))
        elif _is_model_spec(w):
            witnesses.append(w)
        else:
            raise SystemExit(f"openlens: --witness {w!r} is not a file, a preset or hf:<model_id>")
    report = verify(
        a.file,
        text,
        reader=a.reader,
        witnesses=witnesses or None,
        reference=_read_text(a.reference) if a.reference else None,
        strict=a.strict,
        lang=a.lang,
        pages=pages,
        markup=not a.no_markup,
    )
    if a.json and a.json != "-":
        report.to_json(a.json)
    if a.report:
        report.to_html(a.report)
    if a.overlay:
        report.save_overlays(a.overlay, issues_only=a.issues_only)
    if a.json == "-":
        print(report.to_json())
    elif not a.quiet:
        print(report.summary())
        if a.report:
            print(f"\nreport: {a.report}")
    ok = report.passed(a.min_score, allow_critical=a.allow_critical) if a.min_score is not None else True
    return 0 if ok else 1


def _cmd_transcribe(a: argparse.Namespace) -> int:
    from .document import load
    from .readers.hf import HFTranscriber

    tr = HFTranscriber(a.model, device=a.device, max_new_tokens=a.max_new_tokens)
    out = []
    for p in load(a.file):
        out.append(tr(p.image))
    text = "\n\n".join(out)
    if a.out:
        Path(a.out).write_text(text, encoding="utf-8")
    else:
        print(text)
    return 0


def main(argv=None) -> int:
    from . import __version__

    ap = argparse.ArgumentParser(prog="openlens", description="Catch what vision models make up when they read documents.")
    ap.add_argument("--version", action="version", version=f"openlens {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)

    v = sub.add_parser("verify", help="check a model transcription against the document")
    v.add_argument("file", help="PDF or image")
    v.add_argument("--text", "-t", required=True, help="model output: a file, '-' for stdin, or the text itself")
    v.add_argument("--reader", "-r", default="auto", help="auto | pdf | tesseract | doctr | hf:<model> (default: auto)")
    v.add_argument("--witness", "-w", action="append", help="transcript file, or hf:<model> / preset. Repeatable.")
    v.add_argument("--reference", help="trusted reference text instead of reading the document")
    v.add_argument("--lang", default="eng", help="OCR language(s), e.g. eng+deu")
    v.add_argument("--pages", help="1-based page list, e.g. 1,2,5")
    v.add_argument("--strict", action="store_true", help="any changed number/date/ID counts as unsupported")
    v.add_argument("--no-markup", action="store_true", help="do not strip markdown/HTML from the model output")
    v.add_argument("--report", help="write an HTML report here")
    v.add_argument("--json", help="write a JSON report here ('-' for stdout)")
    v.add_argument("--overlay", help="write page overlays (PNG) into this directory")
    v.add_argument("--issues-only", action="store_true", help="overlays show issues only")
    v.add_argument("--min-score", type=float, help="exit 1 if faithfulness is below this (CI gate)")
    v.add_argument("--allow-critical", action="store_true", help="with --min-score, do not fail on critical issues alone")
    v.add_argument("--quiet", "-q", action="store_true")
    v.set_defaults(func=_cmd_verify)

    t = sub.add_parser("transcribe", help="transcribe a document with a Hugging Face model")
    t.add_argument("file")
    t.add_argument("--model", "-m", default="got-ocr2", help="preset or Hugging Face model id (default: got-ocr2)")
    t.add_argument("--device", help="cpu, cuda, mps (default: auto)")
    t.add_argument("--max-new-tokens", type=int, default=4096)
    t.add_argument("--out", "-o", help="write text here instead of stdout")
    t.set_defaults(func=_cmd_transcribe)

    a = ap.parse_args(argv)
    try:
        return a.func(a)
    except SystemExit:
        raise
    except Exception as e:  # exit 2 = error, exit 1 = gate failed
        print(f"openlens: error: {type(e).__name__}: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
