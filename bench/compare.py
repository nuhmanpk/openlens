"""Compare openlens with other tools and common baselines on the same synthetic set.

Every tool sees the same model output, split into the same tokens, and is
scored against the same planted-error ground truth (see synth.py).

    python bench/compare.py --n 10            # text-layer PDFs
    python bench/compare.py --n 6 --ocr       # degraded scans

Tools:
    openlens    this package
    paperpin    field grounding (each token passed as one field), its own PDF/OCR backend
    llmground   field grounding against source text (each token passed as one field)
    difflib     word-level diff vs page text: anything not in an "equal" block is flagged
    jiwer       WER alignment (substitutions/insertions flagged), the standard OCR metric tool
    in-page     naive: flag a token if it appears nowhere on the page

paperpin and llmground are built to check extracted fields, not transcripts.
Passing tokens as fields is the only way they can check a transcript at all.
"""

from __future__ import annotations

import argparse
import random
import sys
import time
import zlib
from collections import Counter
from difflib import SequenceMatcher
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

import openlens  # noqa: E402
from openlens.document import load  # noqa: E402
from openlens.readers import TesseractReader  # noqa: E402
from openlens.text import norm, tokenize_output  # noqa: E402
from openlens.types import Label  # noqa: E402
from run import degrade  # noqa: E402
from synth import CRIT, OK, TEMPLATES, make_doc, simulate  # noqa: E402

FLAGGED = {Label.REWRITTEN, Label.UNSUPPORTED}


# --- tools: each returns {token_start: flagged(bool)} --------------------------


def t_openlens(ctx):
    rep = openlens.verify(ctx["source"], ctx["text"], reader=ctx["reader"])
    return {s.start: s.label in FLAGGED for s in rep.output_spans}


def t_difflib(ctx):
    toks, page = ctx["tokens"], ctx["page_tokens"]
    a = [t.text.lower() for t in toks]
    b = [w.lower() for w in page]
    flagged = {}
    for tag, i1, i2, _, _ in SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        for i in range(i1, i2):
            flagged[toks[i].start] = tag != "equal"
    return flagged


def t_jiwer(ctx):
    import jiwer

    toks, page = ctx["tokens"], ctx["page_tokens"]
    hyp = " ".join(t.text.lower() for t in toks)
    ref = " ".join(w.lower() for w in page)
    out = jiwer.process_words(ref or "x", hyp or "x")
    flagged = {}
    for chunk in out.alignments[0]:
        for i in range(chunk.hyp_start_idx, chunk.hyp_end_idx):
            if i < len(toks):
                flagged[toks[i].start] = chunk.type != "equal"
    return flagged


def t_inpage(ctx):
    page = {norm(w) for w in ctx["page_tokens"]}
    return {t.start: norm(t.text) not in page for t in ctx["tokens"]}


def t_llmground(ctx):
    import llmground

    toks = ctx["tokens"]
    fields = {f"t{i}": t.text for i, t in enumerate(toks)}
    rep = llmground.verify(fields, " ".join(ctx["page_tokens"]))
    out = {}
    for r in rep.results:
        i = int(r.path[1:])
        out[toks[i].start] = r.verdict.value in ("ungrounded", "weak")
    return out


def t_paperpin(ctx):
    import paperpin

    toks = ctx["tokens"]
    fields = {f"t{i}": t.text for i, t in enumerate(toks)}
    res = paperpin.ground(ctx["pdf_bytes"] if ctx["mode"] == "text-layer" else ctx["png_bytes"], fields,
                          use_cache=False)
    out = {}
    for name, fr in res.items():
        i = int(name[1:])
        out[toks[i].start] = fr.status.value in ("not_found", "low_confidence")
    return out


TOOLS = {
    "openlens": t_openlens,
    "paperpin": t_paperpin,
    "llmground": t_llmground,
    "difflib": t_difflib,
    "jiwer": t_jiwer,
    "in-page": t_inpage,
}


def available(name):
    try:
        if name == "paperpin":
            import paperpin  # noqa: F401
        elif name == "llmground":
            import llmground  # noqa: F401
        elif name == "jiwer":
            import jiwer  # noqa: F401
        return True
    except ImportError:
        return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=6)
    ap.add_argument("--ocr", action="store_true")
    ap.add_argument("--tools", default=",".join(TOOLS))
    a = ap.parse_args()
    mode = "scan+tesseract" if a.ocr else "text-layer"
    tools = [t for t in a.tools.split(",") if available(t)]
    stats = {t: Counter() for t in tools}
    times = {t: 0.0 for t in tools}
    pages = 0
    errors = {t: 0 for t in tools}

    for kind in TEMPLATES:
        for i in range(a.n):
            seed = zlib.crc32(f"{kind}-{i}".encode()) & 0xFFFF
            doc = make_doc(kind, seed)
            sim = simulate(doc, seed + 1, markdown=(i % 3 != 2))
            pg = load(doc.pdf)
            if a.ocr:
                rng = random.Random(seed)
                imgs = [degrade(p.image, rng, 1.0) for p in pg]
                tr = TesseractReader()
                page_tokens = []
                for k, im in enumerate(imgs):
                    p = pg[k]
                    p.image = im
                    page_tokens += [w.text for w in tr.read(p)]
                import io

                buf = io.BytesIO()
                imgs[0].save(buf, "PNG")
                ctx_src, reader, png = imgs, "tesseract", buf.getvalue()
            else:
                page_tokens = [w.text for p in pg for w in p.text_words]
                ctx_src, reader, png = doc.pdf, "pdf", None
            pages += len(pg)
            ctx = {"source": ctx_src, "reader": reader, "text": sim.text, "tokens": tokenize_output(sim.text),
                   "page_tokens": page_tokens, "pdf_bytes": doc.pdf, "png_bytes": png, "mode": mode}
            for t in tools:
                t0 = time.perf_counter()
                try:
                    flagged = TOOLS[t](ctx)
                except Exception as e:  # a tool crashing counts as flagging nothing
                    errors[t] += 1
                    if errors[t] == 1:
                        print(f"  [{t}] error: {type(e).__name__}: {str(e)[:120]}")
                    flagged = {}
                times[t] += time.perf_counter() - t0
                st = stats[t]
                for start, _, exp, kind_ in sim.expected:
                    f = flagged.get(start)
                    if f is None:
                        continue
                    if exp == OK:
                        st["ok"] += 1
                        st["fp"] += f
                    else:
                        st["err"] += 1
                        st["tp"] += f
                        st[f"err_{kind_}"] += 1
                        st[f"hit_{kind_}"] += f

    print(f"\n{mode}: {pages} pages, {len(TEMPLATES)} templates x {a.n} docs\n")
    kinds = ["autocorrect", "number", "invent", "substitute"]
    print(f"{'tool':<11} {'precision':>9} {'recall':>7} {'F1':>6} {'FP rate':>8}  " +
          " ".join(f"{k[:10]:>10}" for k in kinds) + f" {'ms/page':>9}")
    for t in tools:
        st = stats[t]
        p = st["tp"] / (st["tp"] + st["fp"]) if st["tp"] + st["fp"] else 0.0
        r = st["tp"] / st["err"] if st["err"] else 0.0
        f1 = 2 * p * r / (p + r) if p + r else 0.0
        fpr = st["fp"] / st["ok"] if st["ok"] else 0.0
        per = " ".join(f"{(st[f'hit_{k}'] / st[f'err_{k}'] if st[f'err_{k}'] else 0):>10.3f}" for k in kinds)
        note = f"  ({errors[t]} docs failed)" if errors[t] else ""
        print(f"{t:<11} {p:>9.3f} {r:>7.3f} {f1:>6.3f} {fpr:>8.2%}  {per} {times[t] / pages * 1000:>9.1f}{note}")


if __name__ == "__main__":
    main()
