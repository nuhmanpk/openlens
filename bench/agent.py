"""Benchmark the agent-facing checks: check_fields, check_quotes, ground.

    .venv/bin/python bench/agent.py --n 30                 # text layer
    .venv/bin/python bench/agent.py --n 10 --ocr           # rasterize + degrade + RapidOCR
    .venv/bin/python bench/agent.py --n 10 --ocr --ocr-reader tesseract
    .venv/bin/python bench/agent.py --n 30 --examples      # print failing cases

Synthetic invoices, receipts and claim forms are drawn with pymupdf in varied
layouts (``Label: value`` inline, label/value columns, label above value, line-item
tables, a right-aligned totals block). Every value on the page is known, so each
planted case has an exact expected status:

check_fields   exact copy / agent-normalized value      -> found
               changed or transposed digit, date +-1 day -> mismatch (page_value = true value)
               value of another same-kind field (swap)  -> mismatch (page_value = true value)
               invented field (no label, value absent)  -> missing
check_quotes   verbatim window / 1 word or number changed / invented sentence
ground         answers mixing true facts and planted wrong numbers, dates, IDs

Wrong values are re-drawn until they do not occur anywhere on the page (as text,
number or date), and swaps are only used between values of the same kind that differ.
"""

from __future__ import annotations

import argparse
import io
import json
import random
import re
import sys
import time
import zlib
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).parent))

import pymupdf as fitz  # noqa: E402
from PIL import Image  # noqa: E402

import openlens  # noqa: E402
from synth import COMPANIES, CITIES, FIRST, ITEMS, LAST, MONTHS, STREETS, SUFFIX, WORDS, _wrap, sentence  # noqa: E402

W, H, M = 595, 842, 48
FS = 10

# --- values ---------------------------------------------------------------------


def fmt_money(c: int) -> str:  # cents -> "$1,250.37"
    return f"${c // 100:,}.{c % 100:02d}"


def plain_money(c: int, rng) -> str:
    whole, cents = c // 100, c % 100
    opts = [f"{whole}.{cents:02d}", f"{whole:,}.{cents:02d}", f"USD {whole}.{cents:02d}"]
    if cents == 0:
        opts.append(str(whole))
    return rng.choice(opts)


DATE_FMTS = ["dmy", "mdy", "iso", "num", "dmy_short"]


def fmt_date(d: Tuple[int, int, int], f: str) -> str:
    y, m, dd = d
    mon = MONTHS[m - 1]
    return {
        "dmy": f"{dd} {mon} {y}",
        "mdy": f"{mon} {dd}, {y}",
        "iso": f"{y}-{m:02d}-{dd:02d}",
        "num": f"{dd:02d}/{m:02d}/{y}",
        "dmy_short": f"{dd} {mon[:3]} {y}",
    }[f]


def shift_date(d, days):
    import datetime as dt

    x = dt.date(*d) + dt.timedelta(days=days)
    return (x.year, x.month, x.day)


@dataclass
class FieldSpec:
    key: str
    label: str
    kind: str          # money | date | id | name | email
    value: str         # as printed
    raw: object = None  # cents / date tuple
    fmt: str = ""


@dataclass
class Synth:
    name: str
    pdf: bytes
    fields: Dict[str, FieldSpec]
    para_words: List[str]
    pay_sentence: str
    swaps: List[Tuple[str, str]]   # (target key, source key or "item:<value>")
    item_amounts: List[int]
    texts: List[str] = field(default_factory=list)   # every string drawn
    numbers: set = field(default_factory=set)        # Decimal of every number drawn
    dates: set = field(default_factory=set)

    def page_has(self, v: str, kind: str) -> bool:
        """Would ``v`` (or the same number/date) be found anywhere on the page?"""
        k = alnum(v)
        if any(k and k in alnum(t) for t in self.texts):
            return True
        return False


def alnum(s: str) -> str:
    return "".join(ch for ch in s.casefold() if ch.isalnum())


# --- drawing ----------------------------------------------------------------------


class Canvas:
    def __init__(self):
        self.doc = fitz.open()
        self.page = self.doc.new_page(width=W, height=H)
        self.texts: List[str] = []

    def put(self, x, y, text, size=FS, font="helv", right=False):
        if right:
            x = x - fitz.get_text_length(text, fontname=font, fontsize=size)
        self.page.insert_text((x, y), text, fontsize=size, fontname=font)
        self.texts.append(text)

    def para(self, y, words, width=W - 2 * M, size=9.5):
        for ln in _wrap(words, width, size, "helv"):
            self.put(M, y, ln, size)
            y += size * 1.45
        return y


def draw_fields(cv: Canvas, y: float, specs: List[FieldSpec], layout: str, colon: bool) -> float:
    c = ":" if colon else ""
    if layout == "inline":
        for s in specs:
            cv.put(M, y, f"{s.label}: {s.value}")
            y += FS * 1.6
    elif layout == "column":
        for s in specs:
            cv.put(M, y, s.label + c, font="hebo")
            cv.put(M + 120, y, s.value)
            y += FS * 1.7
    else:  # stacked grid: label above value, 3 per row
        for i in range(0, len(specs), 3):
            for j, s in enumerate(specs[i : i + 3]):
                x = M + j * 170
                cv.put(x, y, s.label + c, size=8.5, font="hebo")
                cv.put(x, y + 13, s.value)
            y += 36
    return y + 8


def draw_items(cv: Canvas, y: float, rows: List[List[str]]) -> float:
    ncol = len(rows[0])
    cw = (W - 2 * M) / (ncol + 1)
    for ri, r in enumerate(rows):
        for ci, t in enumerate(r):
            font = "hebo" if ri == 0 else "helv"
            if ci == 0:
                cv.put(M + 3, y, t, 9, font)
            else:
                cv.put(M + (ci + 2) * cw - 3, y, t, 9, font, right=True)
        cv.page.draw_line((M, y + 4), (W - M, y + 4), color=(0.8, 0.8, 0.8), width=0.5)
        y += 16
    return y + 10


def draw_totals(cv: Canvas, y: float, specs: List[FieldSpec], layout: str) -> float:
    for s in specs:
        if layout == "inline":
            cv.put(360, y, f"{s.label}: {s.value}")
        else:
            cv.put(360, y, s.label, font="hebo" if s.key == "total" else "helv")
            cv.put(W - M, y, s.value, right=True)
        y += FS * 1.7
    return y + 8


# --- templates ----------------------------------------------------------------------


def person(rng):
    return f"{rng.choice(FIRST)} {rng.choice(LAST)}"


def rdate(rng, y0=2019, y1=2026):
    return (rng.randint(y0, y1), rng.randint(1, 12), rng.randint(14, 27))


def items(rng, n, cents=True):
    rows, amts = [], []
    for _ in range(n):
        q = rng.randint(1, 12)
        p = rng.randint(500, 250_000) if cents else rng.randint(5, 2500) * 100
        rows.append([f"{rng.choice(ITEMS)} {rng.choice(['A', 'B', 'X', 'Pro', 'Mini'])}", str(q), fmt_money(p), fmt_money(q * p)])
        amts.append(q * p)
    return rows, amts


def notes(rng, n=3):
    ws = []
    for _ in range(n):
        ws += [w.text for w in sentence(rng, (9, 16), typo_rate=0)]
    return ws


def build(kind: str, seed: int) -> Synth:
    rng = random.Random(seed)
    cv = Canvas()
    F: Dict[str, FieldSpec] = {}
    layout = rng.choice(["inline", "column", "stacked"])
    tlayout = rng.choice(["inline", "column"])
    colon = rng.random() < 0.6

    def money(key, label, c):
        F[key] = FieldSpec(key, label, "money", fmt_money(c), c)

    def date(key, label, d):
        f = rng.choice(DATE_FMTS)
        F[key] = FieldSpec(key, label, "date", fmt_date(d, f), d, f)

    def simple(key, label, kind_, v):
        F[key] = FieldSpec(key, label, kind_, v)

    if kind == "invoice":
        y = M + 10
        cv.put(M, y, "INVOICE", 18, "hebo")
        cv.put(W - M, y, f"{rng.choice(COMPANIES)} {rng.choice(SUFFIX)}", 10, "hebo", right=True)
        cv.put(W - M, y + 13, f"{rng.choice(STREETS)} Street, {rng.choice(CITIES)}", 9, right=True)
        y += 40
        simple("invoice_number", "Invoice number", "id", f"INV-{rng.randint(2019, 2026)}-{rng.randint(1, 9999):04d}")
        d0 = rdate(rng)
        date("invoice_date", "Invoice date", d0)
        date("due_date", "Due date", shift_date(d0, rng.choice([14, 30, 45])))
        F["due_date"].value = fmt_date(F["due_date"].raw, F["invoice_date"].fmt)
        F["due_date"].fmt = F["invoice_date"].fmt
        simple("customer", "Customer", "name", person(rng))
        fn, ln = F["customer"].value.lower().split()
        simple("email", "Email", "email", f"{fn}.{ln}@example.com")
        simple("vat_id", "VAT ID", "id", f"GB{rng.randint(100_000_000, 999_999_999)}")
        y = draw_fields(cv, y, [F[k] for k in ("invoice_number", "invoice_date", "due_date", "customer", "email", "vat_id")], layout, colon)
        rows, amts = items(rng, rng.randint(3, 7))
        y = draw_items(cv, y, [["Description", "Qty", "Unit price", "Amount"]] + rows)
        sub = sum(amts)
        tax = round(sub * 0.2)
        ship = rng.randint(5, 90) * 100 + rng.choice([0, 50, 99])
        money("subtotal", "Subtotal", sub)
        money("tax", "Tax", tax)
        money("shipping", "Shipping", ship)
        money("total", "Total", sub + tax + ship)
        y = draw_totals(cv, y, [F[k] for k in ("subtotal", "tax", "shipping", "total")], tlayout)
        pay = f"Please remit {F['total'].value} by {F['due_date'].value} quoting {F['invoice_number'].value}."
        swaps = [("total", "subtotal"), ("subtotal", "total"), ("tax", "shipping"), ("due_date", "invoice_date"), ("total", "item")]
    elif kind == "receipt":
        y = M + 10
        cv.put(M, y, "RECEIPT", 18, "hebo")
        cv.put(M, y + 16, f"{rng.choice(COMPANIES)} Store, {rng.choice(CITIES)}", 9)
        y += 44
        simple("receipt_number", "Receipt number", "id", f"R-{rng.randint(10000, 99999)}-{rng.randint(10, 99)}")
        date("date", "Date", rdate(rng))
        simple("cashier", "Cashier", "name", person(rng))
        y = draw_fields(cv, y, [F[k] for k in ("receipt_number", "date", "cashier")], layout, colon)
        rows, amts = items(rng, rng.randint(3, 8))
        y = draw_items(cv, y, [["Item", "Qty", "Price", "Amount"]] + rows)
        sub = sum(amts)
        money("subtotal", "Subtotal", sub)
        money("tax", "Sales tax", round(sub * 0.0825))
        money("tip", "Tip", rng.randint(100, 4000))
        money("total", "Total", sub + F["tax"].raw + F["tip"].raw)
        y = draw_totals(cv, y, [F[k] for k in ("subtotal", "tax", "tip", "total")], tlayout)
        pay = f"Paid {F['total'].value} on {F['date'].value} by card at the main counter."
        swaps = [("total", "subtotal"), ("tax", "tip"), ("total", "item")]
        amts = amts
    else:  # claim form
        y = M + 10
        cv.put(M, y, "Insurance Claim Form", 16, "hebo")
        y += 30
        simple("policy_number", "Policy number", "id", f"PL-{rng.randint(10_000_000, 99_999_999)}")
        simple("claimant", "Claimant", "name", person(rng))
        date("date_of_birth", "Date of birth", rdate(rng, 1950, 2004))
        fn, ln = F["claimant"].value.lower().split()
        simple("email", "Email", "email", f"{fn}{rng.randint(1, 99)}@example.org")
        date("incident_date", "Incident date", rdate(rng))
        money("claim_amount", "Claim amount", rng.randint(10_000, 9_999_999))
        money("deductible", "Deductible", rng.randint(1, 20) * 5000)
        y = draw_fields(cv, y, [F[k] for k in ("policy_number", "claimant", "date_of_birth", "email", "incident_date", "claim_amount", "deductible")], layout, colon)
        amts = []
        pay = f"Claim of {F['claim_amount'].value} lodged after the incident on {F['incident_date'].value}."
        swaps = [("claim_amount", "deductible"), ("incident_date", "date_of_birth")]
    cv.put(M, y + 6, "Notes", 11, "hebo")
    para = notes(rng)
    pw = para[: len(para) // 2] + pay.split() + para[len(para) // 2 :]
    cv.para(y + 24, pw)
    s = Synth(f"{kind}-{seed}", cv.doc.tobytes(), F, pw, pay, swaps, amts, texts=cv.texts)
    # every number and date drawn, for validating planted wrong values
    from openlens.values import parse_dates, parse_number

    toks = [t for x in cv.texts for t in x.split()]
    for a in range(len(toks)):
        for b in range(a + 1, min(a + 5, len(toks) + 1)):
            t = " ".join(toks[a:b]).strip(".,:;")
            n = parse_number(t)
            if n is not None:
                s.numbers.add(n)
            s.dates |= parse_dates(t)
    return s


# --- planted cases ------------------------------------------------------------------


def mutate_digits(v: str, rng, transpose: bool) -> str:
    idx = [i for i, ch in enumerate(v) if ch.isdigit()]
    if transpose:
        pairs = [(i, j) for i, j in zip(idx, idx[1:]) if j == i + 1 and v[i] != v[j]]
        if pairs:
            i, j = rng.choice(pairs)
            l = list(v)
            l[i], l[j] = l[j], l[i]
            return "".join(l)
    i = rng.choice(idx)
    return v[:i] + str((int(v[i]) + rng.randint(1, 9)) % 10) + v[i + 1 :]


def absent(s: Synth, v: str) -> bool:
    """``v`` is nowhere on the page: not as text, not as the same number or date."""
    from openlens.values import parse_dates, parse_number

    if s.page_has(v, ""):
        return False
    n = parse_number(v)
    if n is not None and n in s.numbers:
        return False
    if parse_dates(v) & s.dates:
        return False
    return True


def wrong_value(s: Synth, f: FieldSpec, rng) -> Optional[Tuple[str, str]]:
    for _ in range(40):
        if f.kind == "money":
            how = rng.choice(["digit", "transpose"])
            v = mutate_digits(f.value, rng, how == "transpose")
        elif f.kind == "date":
            how = "date+-1"
            v = fmt_date(shift_date(f.raw, rng.choice([-1, 1])), f.fmt)
        elif f.kind == "id":
            how = "id digit"
            v = mutate_digits(f.value, rng, False)
        else:
            return None
        if v != f.value and absent(s, v):
            return v, how
    return None


def normalized_value(f: FieldSpec, rng) -> Optional[str]:
    if f.kind == "money":
        return plain_money(f.raw, rng)
    if f.kind == "date":
        return fmt_date(f.raw, "mdy" if f.fmt in ("iso", "num") else "iso")
    if f.kind == "name":
        return rng.choice([f.value.upper(), f.value.lower()])
    if f.kind == "id":
        return f.value.lower()
    return None


@dataclass
class Case:
    doc: str
    key: str
    value: str
    expect: str
    case: str
    truth: Optional[str] = None   # the true page value (for mismatch)


def field_cases(s: Synth, rng) -> List[Case]:
    from openlens.values import equivalent

    out = []
    for k, f in s.fields.items():
        out.append(Case(s.name, k, f.value, "found", "exact copy"))
        nv = normalized_value(f, rng)
        if nv is not None:
            out.append(Case(s.name, k, nv, "found", f"normalized {f.kind}"))
        w = wrong_value(s, f, rng)
        if w:
            out.append(Case(s.name, k, w[0], "mismatch", f"wrong: {w[1]}", f.value))
    for tgt, src in s.swaps:
        f = s.fields[tgt]
        v = fmt_money(rng.choice(s.item_amounts)) if src == "item" else s.fields[src].value
        if src != "item" and s.fields[src].kind == "date":
            v = fmt_date(s.fields[src].raw, f.fmt)
        if alnum(v) == alnum(f.value) or equivalent(v, f.value):
            continue
        out.append(Case(s.name, tgt, v, "mismatch", f"swap: {tgt}<-{src}", f.value))
    for key, gen in (("po_number", lambda: f"PO-{rng.randint(10000, 99999)}"),
                     ("order_reference", lambda: f"ORD{rng.randint(100000, 999999)}")):
        for _ in range(20):
            v = gen()
            if absent(s, v):
                out.append(Case(s.name, key, v, "missing", "invented field"))
                break
    return out


INVENTED = [
    "Thank you for your business and prompt payment.",
    "All amounts are shown in US dollars unless stated otherwise.",
    "This document has been approved by the regional finance director.",
    "Goods remain the property of the seller until paid in full.",
    "Late payments will incur interest at the statutory rate.",
    "Please contact our support team with any questions about this claim.",
]


def quote_cases(s: Synth, rng) -> List[Tuple[str, str, str]]:
    """(quote, expected status, case)"""
    pw = s.para_words
    out = []
    for _ in range(2):
        n = rng.randint(6, 14)
        a = rng.randrange(0, len(pw) - n)
        out.append((" ".join(pw[a : a + n]), "verbatim", "verbatim window"))
    out.append((s.pay_sentence, "verbatim", "verbatim with numbers"))
    n = rng.randint(8, 14)
    a = rng.randrange(0, len(pw) - n)
    win = pw[a : a + n]
    cand = [i for i in range(1, n) if not any(ch.isdigit() for ch in win[i]) and len(win[i].strip(".,")) >= 3]
    if cand:
        i = rng.choice(cand)
        old = win[i].strip(".,")
        new = rng.choice([w for w in WORDS if len(w) >= 4 and w != old.lower()])
        win = win[:i] + [win[i].replace(old, new)] + win[i + 1 :]
        q = " ".join(win)
        if alnum(q) not in alnum(" ".join(pw)):
            out.append((q, "close", "1 word changed"))
    money_keys = [k for k, f in s.fields.items() if f.kind == "money" and f.value in s.pay_sentence]
    if money_keys:
        f = s.fields[money_keys[0]]
        w = wrong_value(s, f, rng)
        if w:
            out.append((s.pay_sentence.replace(f.value, w[0]), "close", "number changed"))
    for q in rng.sample(INVENTED, 2):
        out.append((q, "absent", "invented sentence"))
    return out


@dataclass
class Slot:
    start: int
    end: int
    wrong: bool
    case: str


def ground_cases(s: Synth, rng, n=4) -> List[Tuple[str, List[Slot]]]:
    keys = [k for k, f in s.fields.items() if f.kind in ("money", "date", "id", "email")]
    out = []
    for _ in range(n):
        pick = rng.sample(keys, min(len(keys), rng.randint(3, 5)))
        text, slots = "According to the document, ", []
        nwrong = 0
        for i, k in enumerate(pick):
            f = s.fields[k]
            phrase = f"the {f.label.lower()} is "
            text += ("; " if i else "") + phrase
            r = rng.random()
            w = wrong_value(s, f, rng) if r < 0.4 and nwrong < 2 else None
            if w:
                v, case, bad = w[0], f"wrong {f.kind} ({w[1]})", True
                nwrong += 1
            elif r < 0.7 and normalized_value(f, rng) and f.kind in ("money", "date"):
                v, case, bad = normalized_value(f, rng), f"true {f.kind} (normalized)", False
            else:
                v, case, bad = f.value, f"true {f.kind}", False
            slots.append(Slot(len(text), len(text) + len(v), bad, case))
            text += v
        text += "."
        if rng.random() < 0.5:
            n_ = rng.randint(6, 10)
            a = rng.randrange(0, len(s.para_words) - n_)
            win = s.para_words[a : a + n_]
            bad = rng.random() < 0.5
            if bad:
                i = rng.randrange(1, n_)
                win = win[:i] + [rng.choice([w for w in WORDS if len(w) >= 5])] + win[i + 1 :]
            q = " ".join(win).rstrip(".")
            if bad and alnum(q) in alnum(" ".join(s.para_words)):
                bad = False
            text += ' The notes say "'
            slots.append(Slot(len(text), len(text) + len(q), bad, "quote (1 word changed)" if bad else "quote (verbatim)"))
            text += q + '".'
        out.append((text, slots))
    return out


# --- run ----------------------------------------------------------------------------


def baseline(page_text: str, value: str) -> str:
    norm = lambda t: re.sub(r"\s+", " ", t.casefold()).strip()  # noqa: E731
    return "found" if norm(value) in norm(page_text) else "missing"


def same_value(a: Optional[str], b: str) -> bool:
    from openlens.values import equivalent

    return a is not None and (alnum(a) == alnum(b) or equivalent(b, a))


def degrade(im, rng, level=1.0):
    from run import degrade as _d

    return _d(im, rng, level)


def render(pdf: bytes, dpi=200) -> List[Image.Image]:
    d = fitz.open(stream=pdf, filetype="pdf")
    out = []
    for p in d:
        pix = p.get_pixmap(dpi=dpi)
        out.append(Image.open(io.BytesIO(pix.tobytes("png"))).convert("RGB"))
    return out


def new_acc():
    return {
        "fields": defaultdict(Counter), "base": defaultdict(Counter), "pv": Counter(),
        "err": Counter(), "berr": Counter(), "quotes": defaultdict(Counter),
        "gr": Counter(), "gcase": defaultdict(Counter), "ex": defaultdict(list),
        "t_open": [], "t_field": [], "t_fields_all": [], "t_ground": [], "t_quotes": [],
        "tok": defaultdict(list),
    }


def pr(c: Counter, p="tp", fp="fp", fn="fn"):
    P = c[p] / (c[p] + c[fp]) if c[p] + c[fp] else 1.0
    R = c[p] / (c[p] + c[fn]) if c[p] + c[fn] else 1.0
    return P, R


def run_doc(s: Synth, mode: str, reader: str, acc, rng, degrade_level: float):
    t = time.perf_counter()
    if mode == "text":
        doc = openlens.open(s.pdf, reader="auto", cache=False)
    else:
        imgs = [degrade(im, random.Random(zlib.crc32(s.name.encode())), degrade_level) for im in render(s.pdf)]
        t = time.perf_counter()
        doc = openlens.open(imgs, reader=reader, cache=False)
    page_text = doc.text
    doc.read()
    acc["t_open"].append((time.perf_counter() - t) * 1000)

    # 1. check_fields
    cases = field_cases(s, rng)
    for c in cases:
        t = time.perf_counter()
        fr = doc.check_fields({c.key: c.value})
        acc["t_field"].append((time.perf_counter() - t) * 1000)
        r = fr.fields[0]
        acc["fields"][c.case][r.status == c.expect] += 1
        b = baseline(page_text, c.value)
        acc["base"][c.case][b == c.expect] += 1
        pos = c.expect != "found"
        for got, key in ((r.status != "found", "err"), (b != "found", "berr")):
            acc[key]["tp" if pos and got else "fn" if pos else "fp" if got else "tn"] += 1
        if c.expect == "mismatch" and r.status == "mismatch":
            ok = same_value(r.page_value, c.truth)
            acc["pv"][ok] += 1
            if not ok:
                acc["ex"]["page_value"].append(f"{s.name} {c.case}: {c.key}={c.value!r} truth={c.truth!r} page_value={r.page_value!r} [{r.line}] note={r.note!r}")
        if r.status != c.expect:
            acc["ex"]["fields:" + c.case].append(
                f"{s.name} {c.key}={c.value!r} expect {c.expect} got {r.status} page_value={r.page_value!r} [{r.line}] {r.note}".strip())
    full = {k: f.value for k, f in s.fields.items()}
    t = time.perf_counter()
    fr = doc.check_fields(full)
    acc["t_fields_all"].append((time.perf_counter() - t) * 1000)
    # token economy: all fields, two of them wrong
    bad = dict(full)
    for c in [c for c in cases if c.expect == "mismatch"][:2]:
        bad[c.key] = c.value
    fr = doc.check_fields(bad)
    acc["tok"]["check_fields"].append((len(json.dumps(fr.to_agent())), len(json.dumps(fr.to_dict()))))

    # 2. check_quotes
    qc = quote_cases(s, rng)
    t = time.perf_counter()
    qr = doc.check_quotes([q for q, _, _ in qc])
    acc["t_quotes"].append((time.perf_counter() - t) * 1000)
    for (q, exp, case), res in zip(qc, qr.quotes):
        acc["quotes"][case][res.status == exp] += 1
        acc["quotes"]["_errdet"]["tp" if exp != "verbatim" and res.status != "verbatim" else
                                  "fn" if exp != "verbatim" else "fp" if res.status != "verbatim" else "tn"] += 1
        if res.status != exp:
            acc["ex"]["quotes:" + case].append(f"{s.name} {q!r} expect {exp} got {res.status} score={res.score:.2f} page={res.page_text!r} diff={res.diff}")

    # 3. ground
    for text, slots in ground_cases(s, rng):
        t = time.perf_counter()
        gr = doc.ground(text)
        acc["t_ground"].append((time.perf_counter() - t) * 1000)
        for sl in slots:
            cl = [c for c in gr.claims if c.start < sl.end and sl.start < c.end]
            unsup = any(not c.ok for c in cl)
            if not cl:
                got = "not extracted"
                acc["gr"]["fn" if sl.wrong else "missed_true"] += 1
            else:
                got = "unsupported" if unsup else "supported"
                acc["gr"]["tp" if sl.wrong and unsup else "fn" if sl.wrong else "fp" if unsup else "tn"] += 1
            ok = (got == "unsupported") == sl.wrong and got != "not extracted"
            acc["gcase"][sl.case][ok] += 1
            if not ok:
                acc["ex"]["ground:" + sl.case].append(
                    f"{s.name} claim {text[sl.start:sl.end]!r} expect {'unsupported' if sl.wrong else 'supported'} got {got} "
                    f"claims={[(c.text, c.status, c.evidence.text if c.evidence else None) for c in cl]}")
        for c in gr.claims:
            if not any(c.start < sl.end and sl.start < c.end for sl in slots):
                acc["gr"]["extraneous"] += 1
                acc["ex"]["ground:extraneous claim"].append(f"{s.name} {c.text!r} ({c.kind}) in {text!r}")

    # 5. token economy for a full transcription with a few errors (text mode only)
    if mode == "text":
        lines = page_text.split("\n")
        tr = list(lines)
        tk = s.fields["total" if "total" in s.fields else "claim_amount"]
        tr = [ln.replace(tk.value, mutate_digits(tk.value, rng, False), 1) for ln in tr]
        i = max(range(len(tr)), key=lambda j: len(tr[j]))
        ws = tr[i].split()
        ws[len(ws) // 2] = "elephant"
        tr[i] = " ".join(ws)
        del tr[rng.randrange(len(tr))]
        rep = doc.check("\n".join(tr))
        acc["tok"]["doc.check"].append((len(json.dumps(rep.to_agent())), len(json.dumps(rep.to_dict()))))


def table(rows, head):
    print("| " + " | ".join(head) + " |")
    print("|" + "---|" * len(head))
    for r in rows:
        print("| " + " | ".join(str(x) for x in r) + " |")
    print()


def pct(c: Counter):
    n = c[True] + c[False]
    return f"{c[True] / n:.1%} ({c[True]}/{n})" if n else "-"


def ms(v):
    v = sorted(v)
    return f"{sum(v) / len(v):.1f}", f"{v[len(v) // 2]:.1f}", f"{v[int(len(v) * 0.95)]:.1f}"


def report(name, acc, examples):
    print(f"\n## {name}\n")
    print("### check_fields: accuracy by case\n")
    cases = sorted(acc["fields"])
    table([(c, pct(acc["fields"][c]), pct(acc["base"][c])) for c in cases]
          + [("**all**", pct(sum(acc["fields"].values(), Counter())), pct(sum(acc["base"].values(), Counter())))],
          ["case", "openlens", "naive substring baseline"])
    rows = []
    for nm, k in (("openlens", "err"), ("baseline", "berr")):
        P, R = pr(acc[k])
        rows.append((nm, f"{P:.3f}", f"{R:.3f}", f"{2 * P * R / (P + R) if P + R else 0:.3f}", acc[k]["tp"] + acc[k]["fn"], acc[k]["fp"]))
    print("Error detection (positive = planted error; predicted = mismatch or missing):\n")
    table(rows, ["", "precision", "recall", "F1", "planted errors", "false alarms"])
    print(f"page_value correct on detected mismatches: {pct(acc['pv'])}\n")

    print("### check_quotes\n")
    table([(c, pct(acc["quotes"][c])) for c in sorted(acc["quotes"]) if c != "_errdet"], ["case", "accuracy"])
    P, R = pr(acc["quotes"]["_errdet"])
    print(f"non-verbatim detection: precision {P:.3f}  recall {R:.3f}\n")

    print("### ground (claim level)\n")
    table([(c, pct(acc["gcase"][c])) for c in sorted(acc["gcase"])], ["planted claim", "accuracy"])
    g = acc["gr"]
    P, R = pr(g)
    print(f"unsupported detection: precision {P:.3f}  recall {R:.3f}  (wrong claims {g['tp'] + g['fn']}, "
          f"true claims flagged {g['fp']}, true claims not extracted {g['missed_true']}, extraneous claims {g['extraneous']})\n")

    print("### speed (ms)\n")
    table([(k, *ms(acc[k])) for k in ("t_open", "t_field", "t_fields_all", "t_quotes", "t_ground") if acc[k]],
          ["", "mean", "p50", "p95"])
    if acc["tok"]:
        print("### token economy (JSON chars, ~tokens = chars/4, mean per call)\n")
        rows = []
        for k, v in acc["tok"].items():
            a = sum(x for x, _ in v) / len(v)
            d = sum(y for _, y in v) / len(v)
            rows.append((k, f"{a:.0f} (~{a / 4:.0f} tok)", f"{d:.0f} (~{d / 4:.0f} tok)", f"{d / a:.1f}x"))
        table(rows, ["", "to_agent()", "to_dict()", "ratio"])
    if examples:
        print("### failing examples\n")
        for k in sorted(acc["ex"]):
            ex = acc["ex"][k]
            print(f"- **{k}** ({len(ex)})")
            for e in ex[:6]:
                print(f"    - {e}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=30, help="documents (cycling invoice/receipt/form)")
    ap.add_argument("--ocr", action="store_true", help="rasterize, degrade and OCR instead of the text layer")
    ap.add_argument("--ocr-reader", default="rapidocr")
    ap.add_argument("--degrade", type=float, default=1.0)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--examples", action="store_true")
    a = ap.parse_args()
    mode = "ocr" if a.ocr else "text"
    acc = new_acc()
    kinds = ["invoice", "receipt", "form"]
    for i in range(a.n):
        s = build(kinds[i % 3], a.seed * 100_000 + i)
        run_doc(s, mode, a.ocr_reader, acc, random.Random(a.seed * 7919 + i), a.degrade)
    report(f"{'text layer' if mode == 'text' else 'scan + ' + a.ocr_reader} ({a.n} docs)", acc, a.examples)


if __name__ == "__main__":
    main()
