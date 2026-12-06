"""Score openlens on synthetic complex documents with planted VLM errors.

    python bench/run.py                 # text-layer mode (exact evidence)
    python bench/run.py --ocr           # also rasterize + degrade + Tesseract
    python bench/run.py --n 20 --html out/   # more docs, keep HTML reports

Reports token-level precision/recall for flagging errors, recall per error
kind, false-positive rate on faithful tokens, omission detection and speed.
"""

from __future__ import annotations

import argparse
import io
import random
import sys
import time
import zlib
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from PIL import Image, ImageFilter  # noqa: E402

import openlens  # noqa: E402
from openlens.document import load  # noqa: E402
from openlens.types import Label  # noqa: E402
from synth import CRIT, FLAG, OK, TEMPLATES, make_doc, simulate  # noqa: E402

FLAGGED = {Label.REWRITTEN, Label.UNSUPPORTED}


def degrade(im: Image.Image, rng: random.Random, level: float) -> Image.Image:
    """Make a clean render look scanned: slight blur, skew, noise and JPEG artifacts."""
    if level <= 0:
        return im
    im = im.convert("L")
    im = im.rotate(rng.uniform(-0.6, 0.6) * level, resample=Image.BICUBIC, fillcolor=255)
    im = im.filter(ImageFilter.GaussianBlur(0.5 * level))
    px = im.load()
    for _ in range(int(im.width * im.height * 0.002 * level)):
        x, y = rng.randrange(im.width), rng.randrange(im.height)
        px[x, y] = rng.choice((0, 255))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=int(85 - 30 * level))
    return Image.open(io.BytesIO(buf.getvalue())).convert("RGB")


def score(report, sim, acc):
    by_start = {s.start: s for s in report.output_spans}
    for start, end, exp, kind in sim.expected:
        s = by_start.get(start)
        if s is None:
            continue
        flagged = s.label in FLAGGED
        acc["kind_total"][kind] += 1
        if exp == OK:
            acc["ok"] += 1
            acc["fp"] += flagged
            if flagged:
                acc["fp_examples"].append((s.text, s.evidence, s.label.value, kind))
            acc["kind_hit"][kind] += not flagged
        else:
            acc["err"] += 1
            hit = flagged and (exp != CRIT or s.critical)
            acc["tp"] += hit
            acc["kind_hit"][kind] += hit
            if not hit:
                acc["fn_examples"].append((s.text, s.evidence, s.label.value, kind))
    om_pred = Counter(w for s in report.omitted for w in s.text.split())
    om_true = Counter(sim.dropped)
    hit = sum((om_pred & om_true).values())
    acc["om_tp"] += hit
    acc["om_true"] += sum(om_true.values())
    acc["om_pred"] += sum(om_pred.values())


def new_acc():
    return {"ok": 0, "fp": 0, "err": 0, "tp": 0, "om_tp": 0, "om_true": 0, "om_pred": 0,
            "kind_total": Counter(), "kind_hit": Counter(), "fp_examples": [], "fn_examples": [],
            "align_ms": [], "total_ms": [], "pages": 0, "tokens": 0}


def summarize(name, acc, show_examples):
    flagged_pred = acc["tp"] + acc["fp"]
    p = acc["tp"] / flagged_pred if flagged_pred else 1.0
    r = acc["tp"] / acc["err"] if acc["err"] else 1.0
    f1 = 2 * p * r / (p + r) if p + r else 0.0
    fpr = acc["fp"] / acc["ok"] if acc["ok"] else 0.0
    op = acc["om_tp"] / acc["om_pred"] if acc["om_pred"] else 1.0
    orc = acc["om_tp"] / acc["om_true"] if acc["om_true"] else 1.0
    pages = max(acc["pages"], 1)
    print(f"\n=== {name} ===")
    print(f"error flagging   precision {p:.3f}  recall {r:.3f}  F1 {f1:.3f}   ({acc['err']} planted errors)")
    print(f"false positives  {acc['fp']} of {acc['ok']} faithful tokens  ({fpr:.2%})")
    print(f"omissions        precision {op:.3f}  recall {orc:.3f}   ({acc['om_true']} dropped words)")
    print("recall by kind   " + "  ".join(
        f"{k} {acc['kind_hit'][k] / acc['kind_total'][k]:.3f}" for k in sorted(acc["kind_total"])))
    am = sorted(acc["align_ms"])
    tm = sorted(acc["total_ms"])
    print(f"speed            align {sum(am) / pages:.2f} ms/page (p50 doc {am[len(am) // 2]:.1f} ms)   "
          f"end-to-end {sum(tm) / pages:.1f} ms/page   {acc['tokens'] / max(sum(am), 1e-9) * 1000:,.0f} tokens/s align")
    if show_examples:
        for title, ex in (("false positives", acc["fp_examples"]), ("misses", acc["fn_examples"])):
            if ex:
                print(f"  sample {title}:")
                for e in ex[:12]:
                    print(f"    {e}")
    return {"precision": p, "recall": r, "f1": f1, "fpr": fpr, "om_p": op, "om_r": orc}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=10, help="documents per template")
    ap.add_argument("--ocr", action="store_true", help="also run the scanned-image + Tesseract mode")
    ap.add_argument("--degrade", type=float, default=1.0)
    ap.add_argument("--html", help="write HTML reports for the first doc of each template here")
    ap.add_argument("--examples", action="store_true")
    a = ap.parse_args()

    modes = ["text-layer"] + (["scan+tesseract"] if a.ocr else [])
    accs = {m: new_acc() for m in modes}
    for kind in TEMPLATES:
        for i in range(a.n):
            seed = zlib.crc32(f"{kind}-{i}".encode()) & 0xFFFF
            doc = make_doc(kind, seed)
            sim = simulate(doc, seed + 1, markdown=(i % 3 != 2))
            for mode in modes:
                acc = accs[mode]
                t = time.perf_counter()
                if mode == "text-layer":
                    rep = openlens.verify(doc.pdf, sim.text, reader="pdf")
                else:
                    rng = random.Random(seed)
                    imgs = [degrade(p.image, rng, a.degrade) for p in load(doc.pdf)]
                    t = time.perf_counter()
                    rep = openlens.verify(imgs, sim.text, reader="tesseract")
                acc["total_ms"].append((time.perf_counter() - t) * 1000)
                acc["align_ms"].append(rep.timings["align"] * 1000)
                acc["pages"] += len(rep.pages)
                acc["tokens"] += len(rep.output_spans)
                score(rep, sim, acc)
                if a.html and i == 0:
                    Path(a.html).mkdir(parents=True, exist_ok=True)
                    rep.to_html(Path(a.html) / f"{doc.name}-{mode}.html")
    for m in modes:
        summarize(m, accs[m], a.examples)


if __name__ == "__main__":
    main()
