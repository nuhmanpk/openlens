"""Synthetic complex documents + simulated VLM transcriptions with exact ground truth.

Each document is a PDF built from blocks (headings, paragraphs, tables,
key-value forms, two-column body text). The source text contains some typos on
purpose, because real documents do and VLMs "fix" them.

A simulated VLM output is produced from the logical reading order with planted
errors. Every output token carries its expected verdict, and every dropped page
word is recorded, so openlens can be scored token by token.

Error kinds planted (what real VLMs do):
    autocorrect   source typo silently fixed               -> rewritten
    number        digits changed in an amount/date/ID      -> rewritten (critical)
    invent        plausible words that are not on the page -> unsupported
    substitute    a word swapped for an unrelated one      -> rewritten/unsupported
    drop          a whole line left out                    -> omitted
    cosmetic      case, smart quotes, trailing punctuation -> must NOT be flagged
    markdown      tables/headings/bold rendered as markdown -> must NOT be flagged
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

import pymupdf as fitz

WORDS = (
    "the of and to in is that for it as was with be by on not he this are or his from at which but "
    "have an they you were her she there been one all we their has would when if so no will more "
    "can said what about up out them into only its time some could new two may then do first any "
    "like now my such make over our even most me state after also made many did must before back "
    "through year where much your way well down should because each just those people how too "
    "little good very great world own see men work long here between both life being under never "
    "same another know while last might us great old year off come since against go came right "
    "used take three himself few house use during without again place around however home small "
    "found thought went say part once general high upon school every does got united left number "
    "course war until always away something fact water though less public put think almost hand "
    "enough far took head yet government system better set told nothing night end why called "
    "didn eyes find going look asked later knew point next program city business give group toward "
    "young days let room president side social given present several order national possible rather "
    "second face per among form important often things looked early white case john become large big "
    "need four within felt along children saw best church ever least power development light thing "
    "seemed family interest want members mind country area others done turned although open god "
    "service problem certain kind different thus began door help means sense whole matter perhaps "
    "itself york times human law line above name example action company hands local show whether "
    "five history gave today either act feet across taken past quite anything seen having death "
    "experience body word half really week field am car words information period market process "
    "receive separate occurred necessary definitely accommodate committee environment government "
    "independent beginning believe calendar colleague existence foreign guarantee immediately "
    "library maintenance neighbour occasion particularly recommend schedule successful tomorrow"
).split()

TYPO_TARGETS = [w for w in WORDS if len(w) >= 6]

FIRST = "Alice Bruno Chen Divya Emeka Farah Goran Hana Ivan Jonas Keiko Luis Maya Nikos Olu Priya".split()
LAST = "Okafor Lindqvist Moreau Tanaka Haddad Kowalski Mehta Novak Rossi Schmidt Varga Yilmaz".split()
COMPANIES = "Acme Globex Initech Umbrella Stark Wayne Hooli Vandelay Soylent Cyberdyne".split()
SUFFIX = ["Corporation", "Holdings", "Industries", "Laboratories", "Logistics", "Partners"]
STREETS = "Baker Elm Harbour Kings Maple Mill Orchard Station Victoria Willow".split()
CITIES = "Amsterdam Bristol Chennai Dublin Edinburgh Frankfurt Geneva Helsinki Kochi Lisbon".split()
ITEMS = "Widget Bracket Sensor Gasket Bearing Valve Coupling Fastener Actuator Spindle".split()
MONTHS = "January February March April May June July August September October November December".split()


def typo(w: str, rng: random.Random) -> str:
    """Swap two inner letters (the classic typo VLMs autocorrect)."""
    if len(w) < 5:
        return w
    i = rng.randrange(1, len(w) - 2)
    t = w[:i] + w[i + 1] + w[i] + w[i + 2 :]
    return t if t != w else w[:-1]


@dataclass
class GWord:
    text: str                    # as printed on the page
    correct: Optional[str] = None  # the "right" spelling, when the page has a typo


@dataclass
class Block:
    kind: str                         # heading | para | table | kv
    lines: List[List[GWord]] = field(default_factory=list)  # logical lines (table: one row per line)
    cells: List[List[List[GWord]]] = field(default_factory=list)  # table only: row -> cell -> words


@dataclass
class Doc:
    name: str
    blocks: List[Block]
    pdf: bytes = b""


# --- text generators --------------------------------------------------------


def sentence(rng: random.Random, n: Tuple[int, int] = (8, 18), typo_rate: float = 0.04) -> List[GWord]:
    out = []
    for i in range(rng.randint(*n)):
        if rng.random() < 0.15:
            w = rng.choice(TYPO_TARGETS)
        else:
            w = rng.choice(WORDS)
        if i == 0:
            w = w.capitalize()
        if len(w) >= 6 and rng.random() < typo_rate * 4:
            out.append(GWord(typo(w, rng), correct=w))
        else:
            out.append(GWord(w))
    out[-1].text += "."
    if out[-1].correct:
        out[-1].correct += "."
    return out


def words(s: str) -> List[GWord]:
    return [GWord(w) for w in s.split()]


def money(rng) -> str:
    return f"${rng.randint(10, 99_999):,}.{rng.randint(0, 99):02d}"


def date(rng) -> str:
    return f"{rng.randint(1, 28)} {rng.choice(MONTHS)} {rng.randint(2019, 2026)}"


def person(rng) -> str:
    return f"{rng.choice(FIRST)} {rng.choice(LAST)}"


def company(rng) -> str:
    return f"{rng.choice(COMPANIES)} {rng.choice(SUFFIX)}"


# --- document templates -----------------------------------------------------


def invoice(rng) -> List[Block]:
    inv = f"INV-{rng.randint(2019, 2026)}-{rng.randint(1, 9999):04d}"
    b = [Block("heading", [words(f"INVOICE {inv}")])]
    b.append(Block("kv", [
        words(f"Date: {date(rng)}"),
        words(f"Bill to: {company(rng)}"),
        words(f"{rng.randint(1, 400)} {rng.choice(STREETS)} Street, {rng.choice(CITIES)}"),
        words(f"Contact: {rng.choice(FIRST).lower()}.{rng.choice(LAST).lower()}@example.com"),
        words(f"VAT ID: GB{rng.randint(100_000_000, 999_999_999)}"),
    ]))
    rows = [["Item", "Qty", "Unit price", "Amount"]]
    total = 0
    for _ in range(rng.randint(4, 9)):
        q, p = rng.randint(1, 40), rng.randint(5, 2500)
        total += q * p
        rows.append([f"{rng.choice(ITEMS)} {rng.choice(['A', 'B', 'X', 'Pro', 'Mini'])}-{rng.randint(10, 999)}",
                     str(q), f"${p:,}.00", f"${q * p:,}.00"])
    b.append(_table(rows))
    b.append(Block("kv", [words(f"Subtotal: ${total:,}.00"), words(f"Total due: ${total * 1.2:,.2f}")]))
    b.append(Block("para", [sentence(rng), sentence(rng)]))
    return b


def article(rng) -> List[Block]:
    b = [Block("heading", [sentence(rng, (5, 9), 0)[:-1] + [GWord("Study")]])]
    b.append(Block("para", [words(f"{person(rng)}, {person(rng)} and {person(rng)}")]))
    b.append(Block("heading", [words("Abstract")]))
    b.append(Block("para", [sentence(rng) for _ in range(3)]))
    for sec in ("Introduction", "Method", "Results"):
        b.append(Block("heading", [words(f"{rng.randint(1, 9)}. {sec}")]))
        b.append(Block("para", [sentence(rng) for _ in range(rng.randint(3, 6))]))
    return b


def form(rng) -> List[Block]:
    b = [Block("heading", [words("Insurance Claim Form")])]
    b.append(Block("kv", [
        words(f"Policy number: PL-{rng.randint(10_000_000, 99_999_999)}"),
        words(f"Claimant: {person(rng)}"),
        words(f"Date of birth: {rng.randint(1, 28):02d}/{rng.randint(1, 12):02d}/{rng.randint(1950, 2004)}"),
        words(f"Phone: +44 {rng.randint(7000, 7999)} {rng.randint(100_000, 999_999)}"),
        words(f"Email: {rng.choice(FIRST).lower()}{rng.randint(1, 99)}@example.org"),
        words(f"Incident date: {date(rng)}"),
        words(f"Claim amount: {money(rng)}"),
        words(f"Reference: https://claims.example.com/c/{rng.randint(100_000, 999_999)}"),
    ]))
    b.append(Block("heading", [words("Description of incident")]))
    b.append(Block("para", [sentence(rng) for _ in range(4)]))
    return b


def statement(rng) -> List[Block]:
    b = [Block("heading", [words(f"{company(rng)} Quarterly Statement Q{rng.randint(1, 4)} {rng.randint(2019, 2026)}")])]
    rows = [["Account", "Opening", "Debits", "Credits", "Closing"]]
    for _ in range(rng.randint(8, 14)):
        o, d, c = rng.randint(1000, 900_000), rng.randint(0, 50_000), rng.randint(0, 50_000)
        rows.append([f"{rng.randint(1000, 9999)}-{rng.choice(['OPS', 'CAP', 'TAX', 'PAY', 'RES'])}",
                     f"{o:,}", f"{d:,}", f"{c:,}", f"{o - d + c:,}"])
    b.append(_table(rows))
    b.append(Block("para", [sentence(rng) for _ in range(2)]))
    return b


def _table(rows: List[List[str]]) -> Block:
    cells = [[words(c) for c in r] for r in rows]
    return Block("table", lines=[[w for c in r for w in c] for r in cells], cells=cells)


TEMPLATES = {"invoice": invoice, "article": article, "form": form, "statement": statement}


# --- PDF rendering ----------------------------------------------------------

W, H, M = 595, 842, 48  # A4 points, margin


def render_pdf(blocks: List[Block], two_column: bool = False) -> bytes:
    doc = fitz.open()
    page = doc.new_page(width=W, height=H)
    y = M
    col = 0
    col_w = (W - 2 * M - 24) / 2 if two_column else W - 2 * M

    def x0():
        return M + col * (col_w + 24)

    def need(h):
        nonlocal page, y, col
        if y + h > H - M:
            if two_column and col == 0:
                col, y = 1, top_y
            else:
                page = doc.new_page(width=W, height=H)
                col, y = 0, M

    top_y = M
    for bi, b in enumerate(blocks):
        if b.kind == "heading":
            size, font = (15, "hebo") if bi == 0 else (11.5, "hebo")
            if bi == 0:  # title spans full width even in two-column mode
                for ln in _wrap([w.text for w in b.lines[0]], W - 2 * M, size, font):
                    page.insert_text((M, y + size), ln, fontsize=size, fontname=font)
                    y += size * 1.35
                y += 8
                top_y = y
                continue
            need(size * 2)
            page.insert_text((x0(), y + size), " ".join(w.text for w in b.lines[0]), fontsize=size, fontname=font)
            y += size * 1.6
        elif b.kind in ("para", "kv"):
            size = 9.5
            if b.kind == "kv":
                for ln in b.lines:
                    need(size * 1.5)
                    page.insert_text((x0(), y + size), " ".join(w.text for w in ln), fontsize=size, fontname="helv")
                    y += size * 1.5
            else:
                text = [w.text for ln in b.lines for w in ln]
                for ln in _wrap(text, col_w, size, "helv"):
                    need(size * 1.45)
                    page.insert_text((x0(), y + size), ln, fontsize=size, fontname="helv")
                    y += size * 1.45
            y += 7
        elif b.kind == "table":
            size = 8.5
            ncol = len(b.cells[0])
            cw = col_w / ncol
            for ri, row in enumerate(b.cells):
                need(size * 1.9)
                for ci, cell in enumerate(row):
                    txt = " ".join(w.text for w in cell)
                    font = "hebo" if ri == 0 else "helv"
                    tx = x0() + ci * cw + 3
                    if ci > 0:  # right-align numbers
                        tx = x0() + (ci + 1) * cw - 3 - fitz.get_text_length(txt, fontname=font, fontsize=size)
                    page.insert_text((tx, y + size), txt, fontsize=size, fontname=font)
                page.draw_line((x0(), y + size * 1.55), (x0() + col_w, y + size * 1.55), color=(0.8, 0.8, 0.8), width=0.5)
                y += size * 1.9
            y += 8
    return doc.tobytes()


def _wrap(tokens: List[str], width: float, size: float, font: str) -> List[str]:
    lines, cur = [], ""
    for t in tokens:
        cand = (cur + " " + t).strip()
        if fitz.get_text_length(cand, fontname=font, fontsize=size) > width and cur:
            lines.append(cur)
            cur = t
        else:
            cur = cand
    if cur:
        lines.append(cur)
    return lines


def make_doc(kind: str, seed: int) -> Doc:
    rng = random.Random(seed)
    blocks = TEMPLATES[kind](rng)
    two_col = kind == "article"
    return Doc(f"{kind}-{seed}", blocks, render_pdf(blocks, two_column=two_col))


# --- simulated VLM output ---------------------------------------------------

FLAG = "flag"    # expected: rewritten or unsupported
OK = "ok"        # expected: confirmed or normalized
CRIT = "crit"    # expected: flagged AND critical

INVENTED = [
    "Thank you for your business.", "All amounts are in US dollars.", "Payment is due upon receipt.",
    "This document is confidential.", "See appendix for details.", "Approved by the finance team.",
]


@dataclass
class Sim:
    text: str
    expected: List[Tuple[int, int, str, str]]  # (start, end, expectation, error kind)
    dropped: List[str]                         # page words that were left out
    kinds: dict


def simulate(doc: Doc, seed: int, error_rate: float = 1.0, markdown: bool = True) -> Sim:
    """Transcribe a doc like a VLM would, planting errors at ``error_rate`` x the default rates."""
    rng = random.Random(seed)
    p_auto, p_num, p_sub, p_cos, p_drop, p_inv = (x * error_rate for x in (0.7, 0.10, 0.012, 0.05, 0.04, 0.15))
    out: List[str] = []
    expected = []
    dropped: List[str] = []
    kinds = {}
    pos = 0

    def emit(s: str, exp: Optional[str] = None, kind: str = ""):
        nonlocal pos
        if exp is not None:
            expected.append((pos, pos + len(s), exp, kind))
            kinds[kind] = kinds.get(kind, 0) + 1
        out.append(s)
        pos += len(s)

    def emit_words(ws: List[GWord], sep=" "):
        for i, w in enumerate(ws):
            if i:
                emit(sep)
            t, exp, kind = w.text, OK, "copy"
            digits = any(ch.isdigit() for ch in t)
            if w.correct and rng.random() < p_auto:
                t, exp, kind = w.correct, FLAG, "autocorrect"
            elif digits and rng.random() < p_num:
                t2 = _mutate_digits(t, rng)
                if t2 != t:
                    t, exp, kind = t2, CRIT, "number"
            elif not digits and len(t) > 3 and rng.random() < p_sub:
                t, exp, kind = rng.choice([x for x in WORDS if len(x) > 4 and x != t.lower()]), FLAG, "substitute"
                dropped.append(w.text)  # the page word is now missing from the output
            elif rng.random() < p_cos:
                t2 = _cosmetic(t, rng)
                if t2 != t:
                    t, kind = t2, "cosmetic"
            emit(t, exp, kind)

    for b in doc.blocks:
        if b.kind == "heading":
            if markdown:
                emit("## ")
            emit_words(b.lines[0])
            emit("\n\n")
        elif b.kind == "table":
            for ri, row in enumerate(b.cells):
                if ri > 0 and rng.random() < p_drop:
                    dropped.extend(w.text for c in row for w in c)
                    continue
                if markdown:
                    emit("| ")
                    for ci, cell in enumerate(row):
                        if ci:
                            emit(" | ")
                        emit_words(cell)
                    emit(" |\n")
                    if ri == 0:
                        emit("|" + "---|" * len(row) + "\n")
                else:
                    for ci, cell in enumerate(row):
                        if ci:
                            emit("  ")
                        emit_words(cell)
                    emit("\n")
            emit("\n")
        else:
            for li, ln in enumerate(b.lines):
                if len(b.lines) > 1 and rng.random() < p_drop:
                    dropped.extend(w.text for w in ln)
                    continue
                if b.kind == "kv" and markdown and ":" in " ".join(w.text for w in ln[:3]):
                    k = next(i for i, w in enumerate(ln) if w.text.endswith(":"))
                    emit("**")
                    emit_words(ln[: k + 1])
                    emit("** ")
                    emit_words(ln[k + 1 :])
                else:
                    emit_words(ln)
                emit("\n" if b.kind == "kv" else " ")
            if rng.random() < p_inv:
                inv = rng.choice(INVENTED).split()
                for i, w in enumerate(inv):
                    if i:
                        emit(" ")
                    emit(w, FLAG, "invent")
            emit("\n\n")
    return Sim("".join(out), expected, dropped, kinds)


def _mutate_digits(t: str, rng) -> str:
    idx = [i for i, ch in enumerate(t) if ch.isdigit()]
    if len(idx) >= 2 and rng.random() < 0.6:
        i, j = rng.sample(idx, 2)
        if t[i] != t[j]:
            l = list(t)
            l[i], l[j] = l[j], l[i]
            return "".join(l)
    i = rng.choice(idx)
    return t[:i] + str((int(t[i]) + rng.randint(1, 8)) % 10) + t[i + 1 :]


def _cosmetic(t: str, rng) -> str:
    r = rng.random()
    if r < 0.4 and t[:1].isalpha():
        return t[0].swapcase() + t[1:]
    if r < 0.7 and t[-1:] in ".,:;":
        return t[:-1]
    return t.upper() if len(t) > 2 and t.isalpha() else t
