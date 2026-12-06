"""Generate assets/how-it-works.svg: an exploded, inside-out view of the openlens pipeline."""

from html import escape

W = 1000
INK, PANEL, PANEL2, LINE = "#0E1116", "#161B22", "#1C222B", "#2A313C"
TXT, MUTE, LIME = "#F0F3F6", "#8B949E", "#C8F560"
OK, NORM, RW, UN, OM = "#22C55E", "#84CC16", "#F59E0B", "#F43F5E", "#818CF8"
MONO = "ui-monospace,SFMono-Regular,Menlo,Consolas,monospace"
SANS = "ui-sans-serif,-apple-system,'Segoe UI',Inter,Helvetica,Arial,sans-serif"
CW = 7.8  # monospace char width at 13px

out = []


def add(s):
    out.append(s)


def text(x, y, s, size=13, color=TXT, weight=400, font=SANS, anchor="start", extra=""):
    add(f'<text x="{x}" y="{y}" font-family="{font}" font-size="{size}" fill="{color}" '
        f'font-weight="{weight}" text-anchor="{anchor}" {extra}>{escape(s)}</text>')


def chip(x, y, s, color=TXT, stroke=LINE, fill=PANEL2, size=13, cls="", strike=False):
    w = len(s) * CW * size / 13 + 14
    add(f'<g class="{cls}"><rect x="{x}" y="{y}" width="{w:.1f}" height="24" rx="6" fill="{fill}" stroke="{stroke}" stroke-width="1.2"/>')
    deco = ' text-decoration="line-through"' if strike else ""
    add(f'<text x="{x + 7}" y="{y + 16.5}" font-family="{MONO}" font-size="{size}" fill="{color}"{deco}>{escape(s)}</text></g>')
    return w


def panel(x, y, w, h, fill=PANEL, stroke=LINE, rx=14):
    add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" stroke="{stroke}"/>')


SCENE = 10.0           # seconds per scene
N_SCENES = 9
TOTAL = SCENE * N_SCENES
FW, FH = 1280, 720    # 16:9 frame
AREA_TOP, AREA_BOT = 96, 616
stages = []
LABELS = ["Read", "Split", "Anchor", "Layout", "Align", "Judge", "Re-read", "Witness", "Report"]


def _end_stage(y):
    if stages and "end" not in stages[-1]:
        stages[-1]["end"] = y
        add("</g></g>")


def section(y, n, title, caption):
    _end_stage(y)
    stages.append({"n": n, "start": y - 8})
    add(f"@@OPEN{n}@@")
    add(f'<circle cx="64" cy="{y + 14}" r="16" fill="{LIME}"/>')
    text(64, y + 19, str(n), 14, INK, 700, anchor="middle")
    text(94, y + 20, title, 22, TXT, 700)
    text(94, y + 44, caption, 14, MUTE)


def connector(y1, y2, lanes=None, merge=False):
    _end_stage(y1 - 10)


def curve(x1, y1, x2, y2, color, cls="flow", width=1.6, bend=0.5):
    my = y1 + (y2 - y1) * bend
    add(f'<path d="M{x1} {y1} C{x1} {my} {x2} {my} {x2} {y2}" fill="none" stroke="{color}" stroke-width="{width}" class="{cls}"/>')


y = 140

# ---------------------------------------------------------------- 1 input
section(y, 1, "Two readings of one page", "What is printed on the page, and what the vision model says is printed.")
y += 70
# page
px, py, pw, ph = 56, y, 420, 300
panel(px, py, pw, ph, fill="#FBFBF8", stroke="#FBFBF8")
lines = [("INVOICE  INV-2024-0042", 15, 700), ("Date: 12 March 2024", 12, 400), ("Bill to: Acme Corporation", 12, 400)]
ly = py + 38
for s, sz, wt in lines:
    add(f'<text x="{px+24}" y="{ly}" font-family="{SANS}" font-size="{sz}" font-weight="{wt}" fill="#111">{escape(s)}</text>')
    ly += 26
rows = [("Item", "Qty", "Unit price", "Amount"), ("Widget recieve", "3", "$1,250.00", "$3,750.00"), ("Bolt M8", "9", "$12.00", "$108.00")]
ty = ly + 8
for i, r in enumerate(rows):
    xs = [px + 24, px + 190, px + 250, px + 340]
    for j, c in enumerate(r):
        add(f'<text x="{xs[j]}" y="{ty}" font-family="{SANS}" font-size="12" font-weight="{700 if i == 0 else 400}" fill="#111">{escape(c)}</text>')
    add(f'<line x1="{px+24}" y1="{ty+7}" x2="{px+pw-24}" y2="{ty+7}" stroke="#DDD"/>')
    ty += 26
add(f'<text x="{px+24}" y="{ty+18}" font-family="{SANS}" font-size="12" fill="#111">Total due: $3,858.00</text>')
add(f'<text x="{px+24}" y="{ty+44}" font-family="{SANS}" font-size="12" fill="#111">Please pay within 30 days.</text>')
add(f'<rect class="scan" x="{px}" y="{py}" width="{pw}" height="3" fill="{LIME}" opacity="0.9"/>')
text(px, py + ph + 26, "the page  (PDF or scan)", 13, MUTE, font=MONO)
# model output
mx, my_, mw = 524, y, 420
panel(mx, my_, mw, ph)
md = ["## INVOICE INV-2024-0042", "**Date:** 12 March 2024", "**Bill to:** Acme Corp", "",
      "| Item | Qty | Unit price | Amount |", "|---|---|---|---|", "| Widget receive | 3 | $1,520.00 | $3,750.00 |",
      "| Bolt M8 | 9 | $12.00 | $108.00 |", "", "Total due: $3,858.00", "Thank you for your business!"]
ly = my_ + 32
for s in md:
    add(f'<text x="{mx+20}" y="{ly}" font-family="{MONO}" font-size="12" fill="{TXT}">{escape(s)}</text>')
    ly += 23
text(mx, my_ + ph + 26, "the model's transcription  (markdown)", 13, MUTE, font=MONO)
y += ph + 50
connector(y, y + 40, lanes=[266, 734])
y += 60

# ---------------------------------------------------------------- 2 break apart
section(y, 2, "Break both apart", "The page becomes words with boxes and confidence. The output becomes tokens; markup falls away.")
y += 76
panel(56, y, 420, 230)
text(76, y + 28, "page words", 12, MUTE, font=MONO)
words = [("INVOICE", .99), ("INV-2024-0042", .97), ("Date:", .98), ("12", .99), ("March", .99), ("2024", .98),
         ("Bill", .99), ("to:", .97), ("Acme", .99), ("Corporation", .96), ("Widget", .98), ("recieve", .91),
         ("3", .88), ("$1,250.00", .95), ("$3,750.00", .96), ("Bolt", .98), ("M8", .93), ("Please", .99)]
wx, wy = 76, y + 44
for w, c in words:
    ww = len(w) * CW + 14
    if wx + ww > 456:
        wx, wy = 76, wy + 44
    chip(wx, wy, w)
    add(f'<text x="{wx + ww / 2}" y="{wy + 36}" font-family="{MONO}" font-size="9.5" fill="{MUTE}" text-anchor="middle">{c:.2f}</text>')
    wx += ww + 8
panel(524, y, 420, 230)
text(544, y + 28, "model tokens  (offsets kept)", 12, MUTE, font=MONO)
toks = ["INVOICE", "INV-2024-0042", "Date:", "12", "March", "2024", "Bill", "to:", "Acme", "Corp", "Widget",
        "receive", "3", "$1,520.00", "$3,750.00", "Thank", "you", "for"]
tx, tyy = 544, y + 44
for k, t in enumerate(toks):
    tw = len(t) * CW + 14
    if tx + tw > 924:
        tx, tyy = 544, tyy + 44
    chip(tx, tyy, t)
    tx += tw + 8
# falling markup
for k, (m, dx) in enumerate([("##", 0), ("**", 60), ("|", 120), ("|---|", 160), ("**", 240), ("|", 300)]):
    add(f'<g class="fall" style="animation-delay:{k * 0.35:.2f}s"><text x="{560 + dx}" y="{y + 214}" font-family="{MONO}" '
        f'font-size="13" fill="{MUTE}" text-decoration="line-through">{escape(m)}</text></g>')
y += 250
connector(y, y + 40, lanes=[266, 734], merge=True)
y += 60

# ---------------------------------------------------------------- 3 anchor + moves
section(y, 3, "Anchor what matches, find what moved", "A fast diff pins the faithful parts. Blocks read in a different order are found anywhere.")
y += 76
panel(56, y, 888, 210)
top = ["INVOICE", "INV-2024-0042", "Date:", "12", "March", "2024", "Bill", "to:", "Acme"]
bot = ["Bill", "to:", "Acme", "INVOICE", "INV-2024-0042", "Date:", "12", "March", "2024"]  # page read sidebar first
x = 80
pos = {}
for t in top:
    moved = t in ("Bill", "to:", "Acme")
    w = chip(x, y + 30, t, stroke=LIME if moved else OK)
    pos[t] = x + w / 2
    x += w + 10
x = 80
for t in bot:
    moved = t in ("Bill", "to:", "Acme")
    w = chip(x, y + 120, t, stroke=LIME if moved else OK)
    col = LIME if moved else OK
    curve(pos[t], y + 54, x + w / 2, y + 120, col, width=1.6 if moved else 1.2)
    x += w + 10
text(700, y + 92, "moved block →  matched", 12, LIME, font=MONO)
text(80, y + 22, "model", 11, MUTE, font=MONO)
text(80, y + 168, "page", 11, MUTE, font=MONO)
text(80, y + 194, "The page lists the address block first. Runs of 3+ words are matched wherever they sit.", 13, MUTE)
y += 230
connector(y, y + 40)
y += 60

# ---------------------------------------------------------------- 4 layout
section(y, 4, "Match tables by position, not reading order", "OCR read the table column by column. The model read it row by row. Boxes settle it.")
y += 76
panel(56, y, 888, 250)
grid = [["Item", "Qty", "Unit price"], ["Widget", "3", "$1,250.00"], ["Bolt M8", "9", "$12.00"]]
gx, gy = 96, y + 40
order = 1
cells = {}
for j in range(3):  # OCR order: down columns
    for i in range(3):
        cx, cy = gx + j * 130, gy + i * 56
        add(f'<rect x="{cx}" y="{cy}" width="118" height="40" rx="6" fill="{PANEL2}" stroke="{LINE}"/>')
        text(cx + 10, cy + 25, grid[i][j], 13, TXT, font=MONO)
        add(f'<circle cx="{cx + 106}" cy="{cy + 8}" r="8" fill="{OM}"/>')
        text(cx + 106, cy + 12, str(order), 10, INK, 700, anchor="middle")
        cells[(i, j)] = (cx, cy)
        order += 1
text(gx, y + 222, "OCR reading order (1 → 9)", 12, MUTE, font=MONO)
# model rows
rx0 = 560
text(rx0, y + 34, "model, row by row", 12, MUTE, font=MONO)
for i, row in enumerate(grid):
    xx = rx0
    for j, c in enumerate(row):
        changed = (i, j) == (1, 2)
        stroke = RW if changed else OK
        w = chip(xx, y + 48 + i * 56, "$1,520.00" if changed else c, stroke=stroke, color=RW if changed else TXT)
        xx += w + 10
    cx, cy = cells[(i, 2)]
    add(f'<path d="M{cx + 124} {cy + 20} L{rx0 - 10} {y + 60 + i * 56}" stroke="{RW if i == 1 else "#2F6F45"}" stroke-width="1.4" class="flow"/>')
text(rx0, y + 222, "same row → paired: $1,520.00 vs $1,250.00", 12, RW, font=MONO)
y += 270
connector(y, y + 40)
y += 60

# ---------------------------------------------------------------- 5 DP gaps
section(y, 5, "Align what is left", "Dynamic programming pairs changed words, splits and merges. Weak pairs never beat leaving a word alone.")
y += 76
panel(56, y, 888, 280)
cand = ["Acme", "Corp", "Widget", "receive"]
ref = ["Acme", "Corporation", "Widget", "recieve"]
ox, oy, cs = 230, y + 60, 46
for i, c in enumerate(cand):
    text(ox - 12, oy + i * cs + 28, c, 13, TXT, font=MONO, anchor="end")
for j, r in enumerate(ref):
    add(f'<text x="{ox + j * 110 + 55}" y="{oy - 14}" font-family="{MONO}" font-size="12" fill="{MUTE}" text-anchor="middle">{escape(r)}</text>')
sims = [[1, .4, 0, 0], [.4, .6, 0, 0], [0, 0, 1, .2], [0, 0, .1, .71]]
for i in range(4):
    for j in range(4):
        v = sims[i][j]
        on = i == j
        fill = (OK if v == 1 else RW) if on else PANEL2
        op = 0.85 if on else 0.6
        add(f'<rect x="{ox + j * 110 + 6}" y="{oy + i * cs + 4}" width="98" height="{cs - 8}" rx="6" fill="{fill}" fill-opacity="{op if on else 1}" stroke="{LINE}"/>')
        text(ox + j * 110 + 55, oy + i * cs + 29, f"{v:.2f}", 12, INK if on else MUTE, 600 if on else 400, MONO, "middle")
add(f'<path d="M{ox + 104} {oy + 4} L{ox + 116} {oy + cs + 4} M{ox + 214} {oy + cs + 4 + cs - 8} L{ox + 226} {oy + 2 * cs + 4} '
    f'M{ox + 324} {oy + 2 * cs + cs - 4} L{ox + 336} {oy + 3 * cs + 4}" fill="none" stroke="{LIME}" stroke-width="3" stroke-linecap="round"/>')
text(ox + 220, oy + 4 * cs + 22, "best path: Acme→Acme, Corp→Corporation, Widget→Widget, receive→recieve", 12, LIME, font=MONO, anchor="middle")
text(700, y + 80, "similarity = Levenshtein", 13, MUTE, font=MONO)
text(700, y + 104, "+ abbreviation rule", 13, MUTE, font=MONO)
text(700, y + 128, "+ same-shape numbers", 13, MUTE, font=MONO)
text(700, y + 166, "can not  ⇄  cannot", 13, TXT, font=MONO)
text(700, y + 190, "1 : 2 and 2 : 1 pairs", 13, MUTE, font=MONO)
y += 300
connector(y, y + 40)
y += 60

# ---------------------------------------------------------------- 6 label
section(y, 6, "Judge every pair", "Strict where a wrong answer costs money. Forgiving where only formatting differs.")
y += 76
panel(56, y, 888, 300)
rules = [
    ("exact match", "Widget = Widget", "confirmed", OK),
    ("only case, punctuation, spacing, look-alikes", "“Hello,” ≈ Hello", "normalized", NORM),
    ("number, date, amount, ID changed", "$1,520.00 ≠ $1,250.00", "rewritten · critical", RW),
    ("same word, changed", "receive ← recieve", "rewritten", RW),
    ("nothing on the page backs it", "Thank you for your business!", "unsupported", UN),
    ("on the page, not in the output", "Please pay within 30 days.", "omitted", OM),
]
for k, (rule, ex, lab, col) in enumerate(rules):
    yy = y + 26 + k * 44
    text(84, yy + 17, rule, 14, TXT)
    text(470, yy + 17, ex, 13, MUTE, font=MONO)
    lw = len(lab) * 7.4 + 24
    add(f'<rect x="{920 - lw}" y="{yy}" width="{lw}" height="26" rx="13" fill="{col}" fill-opacity="0.16" stroke="{col}"/>')
    text(920 - lw / 2, yy + 17.5, lab, 12.5, col, 600, MONO, "middle")
y += 320
connector(y, y + 40)
y += 60

# ---------------------------------------------------------------- 7 re-read
section(y, 7, "Look closer before blaming the model", "OCR missed the 9? Crop that exact spot, denoise, upscale, read again.")
y += 76
panel(56, y, 888, 210)
add(f'<rect x="96" y="{y + 50}" width="300" height="40" rx="6" fill="#FBFBF8"/>')
add(f'<text x="112" y="{y + 76}" font-family="{SANS}" font-size="12" fill="#111">Bolt M8</text>')
add(f'<text x="250" y="{y + 76}" font-family="{SANS}" font-size="9" fill="#555" opacity="0.55">9</text>')
add(f'<text x="300" y="{y + 76}" font-family="{SANS}" font-size="12" fill="#111">$12.00</text>')
add(f'<circle cx="253" cy="{y + 72}" r="22" fill="none" stroke="{LIME}" stroke-width="3"/>')
add(f'<line x1="269" y1="{y + 88}" x2="292" y2="{y + 111}" stroke="{LIME}" stroke-width="5" stroke-linecap="round"/>')
text(96, y + 140, "page-wide OCR: no evidence for “9”", 13, UN, font=MONO)
add(f'<path d="M420 {y + 70} L520 {y + 70}" stroke="{LIME}" stroke-width="2" class="flow" marker-end="url(#arrow)"/>')
add(f'<rect x="540" y="{y + 30}" width="140" height="96" rx="8" fill="#FBFBF8"/>')
add(f'<text x="610" y="{y + 100}" font-family="{SANS}" font-size="64" font-weight="500" fill="#111" text-anchor="middle">9</text>')
text(700, y + 74, "re-read →  “9”", 15, OK, 600, MONO)
text(700, y + 100, "confirmed (recheck)", 13, MUTE, font=MONO)
text(96, y + 182, "Only disputed words are re-read, so it stays cheap.", 13, MUTE)
y += 230
connector(y, y + 40)
y += 60

# ---------------------------------------------------------------- 8 witnesses
section(y, 8, "Ask other models (optional)", "Local Hugging Face models, your API, or saved transcripts. Disagreement is a strong signal.")
y += 76
panel(56, y, 888, 220)
chip(420, y + 96, "“faint”", stroke=RW)
for k, (name, agree) in enumerate([("got-ocr2", True), ("xiaomi-ocr", True), ("your API", False)]):
    cx = 160 + k * 340 if k != 1 else 500
    cy = y + 40 if k != 1 else y + 170
    if k == 1:
        cx, cy = 160, y + 170
    if k == 2:
        cx, cy = 840, y + 110
    if k == 0:
        cx, cy = 160, y + 50
    col = OK if agree else UN
    add(f'<rect x="{cx - 70}" y="{cy - 18}" width="140" height="36" rx="18" fill="{PANEL2}" stroke="{col}"/>')
    text(cx, cy + 5, name, 13, TXT, font=MONO, anchor="middle")
    curve(cx + (70 if cx < 420 else -70), cy, 455, y + 108, col, width=1.4, bend=0.0)
text(560, y + 170, "support 2/3 · reader unsure → rescued", 13, OK, font=MONO)
text(560, y + 194, "witnesses never overturn an exact page match", 12, MUTE, font=MONO)
y += 240
connector(y, y + 40)
y += 60

# ---------------------------------------------------------------- 9 output
section(y, 9, "Put it back together", "Every verdict maps back to the exact characters the model wrote and a box on the page.")
y += 76
panel(56, y, 888, 330)
text(84, y + 50, "75.0%", 38, TXT, 700)
text(84, y + 72, "FAITHFULNESS", 11, MUTE, 600)
text(250, y + 50, "84.4%", 38, TXT, 700)
text(250, y + 72, "COVERAGE", 11, MUTE, 600)
for k, (lab, col, n) in enumerate([("confirmed", OK, 24), ("rewritten", RW, 3), ("unsupported", UN, 5), ("omitted", OM, 5)]):
    xx = 470 + k * 118
    add(f'<circle cx="{xx}" cy="{y + 40}" r="5" fill="{col}"/>')
    text(xx + 10, y + 45, f"{lab} {n}", 12.5, TXT, font=MONO)
# reassembled text with highlights
segs = [("## INVOICE INV-2024-0042", None), ("**Bill to:** Acme ", None), ("Corp", RW), ("", None)]
ly = y + 116
line1 = [("| Widget ", None), ("receive", RW), (" | 3 | ", None), ("$1,520.00", RW), (" | $3,750.00 |", None)]
line2 = [("Total due: $3,858.00 ", None)]
line3 = [("Thank you for your business!", UN)]
line4 = [("Please pay within 30 days.", OM)]
for li, ln in enumerate([[("Bill to: Acme ", None), ("Corp", RW)], line1, line2, line3, line4]):
    xx = 84
    for s, col in ln:
        w = len(s) * CW
        if col:
            add(f'<rect x="{xx - 2}" y="{ly - 16}" width="{w + 4}" height="22" rx="4" fill="{col}" fill-opacity="0.18"/>')
            add(f'<line x1="{xx - 2}" y1="{ly + 6}" x2="{xx + w + 2}" y2="{ly + 6}" stroke="{col}" stroke-width="2"/>')
        deco = ' text-decoration="line-through"' if col == OM else ""
        add(f'<text x="{xx}" y="{ly}" font-family="{MONO}" font-size="13" fill="{col or TXT}"{deco}>{escape(s)}</text>')
        xx += w
    ly += 38
# json + gate
add(f'<rect x="600" y="{y + 92}" width="320" height="210" rx="10" fill="{INK}" stroke="{LINE}"/>')
js = ['{', '  "label": "rewritten",', '  "text": "$1,520.00",', '  "evidence": "$1,250.00",', '  "critical": true,',
      '  "bbox": [512, 388, 601, 406],', '  "start": 141, "end": 150', '}']
for k, s in enumerate(js):
    text(618, y + 118 + k * 22, s, 12, LIME if "critical" in s else TXT, font=MONO)
text(84, y + 312, "$ openlens verify invoice.pdf -t out.md --min-score 0.95   →   exit 1", 13, MUTE, font=MONO)
y += 360

_end_stage(y - 20)

body = "".join(out)
for st in stages:
    h = st["end"] - st["start"]
    sc = min(1.3, (AREA_BOT - AREA_TOP) / h, (FW - 60) / 920)
    tx = FW / 2 - 500 * sc
    ty = AREA_TOP + ((AREA_BOT - AREA_TOP) - h * sc) / 2 - st["start"] * sc
    k = st["n"] - 1
    body = body.replace(f"@@OPEN{st['n']}@@",
        f'<g class="scene" style="animation-delay:{k * SCENE:.1f}s"><g transform="translate({tx:.1f} {ty:.1f}) scale({sc:.3f})">')

# --- frame chrome: header, counter, stepper, progress
chrome = []
def c(s_): chrome.append(s_)
c(f'<rect width="{FW}" height="{FH}" fill="{INK}"/>')
c(f'<g transform="translate(40 26) scale(0.42)"><circle cx="45" cy="40" r="30" fill="none" stroke="{TXT}" stroke-width="9"/>'
  f'<circle cx="75" cy="40" r="30" fill="none" stroke="{TXT}" stroke-width="9"/>'
  f'<path class="pulse" d="M60 14.02A30 30 0 0 1 60 65.98A30 30 0 0 1 60 14.02Z" fill="{LIME}"/></g>')
c(f'<text x="98" y="52" font-family="{SANS}" font-size="20" font-weight="700" fill="{TXT}">How openlens reads a document</text>')
for k in range(N_SCENES):
    c(f'<text class="tick" style="animation-delay:{k * SCENE:.1f}s" x="{FW - 40}" y="52" font-family="{MONO}" font-size="15" '
      f'fill="{MUTE}" text-anchor="end">scene <tspan fill="{LIME}" font-weight="700">{k + 1}</tspan> / {N_SCENES}</text>')
c(f'<line x1="40" y1="76" x2="{FW - 40}" y2="76" stroke="{LINE}"/>')
# stepper
sx0, sx1, sy = 120, FW - 120, 664
c(f'<line x1="{sx0}" y1="{sy}" x2="{sx1}" y2="{sy}" stroke="{LINE}" stroke-width="3" stroke-linecap="round"/>')
c(f'<line class="progress" x1="{sx0}" y1="{sy}" x2="{sx1}" y2="{sy}" stroke="{LIME}" stroke-width="3" stroke-linecap="round" '
  f'pathLength="1" stroke-dasharray="1 1"/>')
for k, lab in enumerate(LABELS):
    x = sx0 + (sx1 - sx0) * k / (N_SCENES - 1)
    c(f'<circle cx="{x}" cy="{sy}" r="7" fill="{PANEL2}" stroke="{LINE}" stroke-width="2"/>')
    c(f'<circle class="tick" style="animation-delay:{k * SCENE:.1f}s" cx="{x}" cy="{sy}" r="9" fill="{LIME}"/>')
    c(f'<text x="{x}" y="{sy + 30}" font-family="{MONO}" font-size="12" fill="{MUTE}" text-anchor="middle">{lab}</text>')
    c(f'<text class="tick" style="animation-delay:{k * SCENE:.1f}s" x="{x}" y="{sy + 30}" font-family="{MONO}" font-size="12" '
      f'fill="{LIME}" font-weight="700" text-anchor="middle">{lab}</text>')
    c(f'<rect class="tick" style="animation-delay:{k * SCENE:.1f}s" x="{x - 26}" y="{sy + 36}" width="52" height="2" fill="{LIME}"/>')
H = FH
W_OUT = FW
style = f"""<style>
text{{white-space:pre}}
.flow{{stroke-dasharray:6 6;animation:flow 1.4s linear infinite}}
@keyframes flow{{to{{stroke-dashoffset:-24}}}}
.scan{{animation:scan 3.2s ease-in-out infinite}}
@keyframes scan{{0%,100%{{transform:translateY(0)}}50%{{transform:translateY(296px)}}}}
.pulse{{animation:pulse 2.4s ease-in-out infinite;transform-origin:60px 40px}}
@keyframes pulse{{0%,100%{{opacity:1}}50%{{opacity:.55}}}}
.fall{{animation:fall 2.8s ease-in infinite}}
@keyframes fall{{0%{{opacity:0;transform:translateY(-14px)}}20%{{opacity:1}}100%{{opacity:0;transform:translateY(26px)}}}}
.scene{{opacity:0;animation:scene {TOTAL}s linear infinite}}
@keyframes scene{{0%{{opacity:0;transform:translateX(60px)}}{100*0.6/TOTAL:.3f}%{{opacity:1;transform:none}}{100*(SCENE-0.5)/TOTAL:.3f}%{{opacity:1;transform:none}}{100*SCENE/TOTAL:.3f}%{{opacity:0;transform:translateX(-60px)}}100%{{opacity:0;transform:translateX(-60px)}}}}
.tick{{opacity:0;animation:tick {TOTAL}s step-end infinite}}
@keyframes tick{{0%{{opacity:1}}{100*SCENE/TOTAL:.3f}%{{opacity:0}}100%{{opacity:0}}}}
.progress{{stroke-dashoffset:1;animation:progress {TOTAL}s linear infinite}}
@keyframes progress{{from{{stroke-dashoffset:1}}to{{stroke-dashoffset:0}}}}
@keyframes rise{{from{{opacity:0;transform:translateY(18px)}}to{{opacity:1;transform:none}}}}
@media (prefers-reduced-motion:reduce){{.flow,.scan,.pulse,.fall,.progress{{animation:none}}}}
</style>
<defs><marker id="arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto">
<path d="M0 0L10 5L0 10z" fill="{LIME}"/></marker></defs>"""

svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W_OUT} {H}" width="{W_OUT}" height="{H}" role="img" aria-labelledby="t d" xml:space="preserve">'
       f'<title id="t">How openlens works</title><desc id="d">An invoice and a model transcription are broken into words, '
       f'aligned, matched by layout, judged, re-read and cross-checked, then reassembled into a report.</desc>'
       + style + "".join(chrome) + body + "</svg>")
open(str(__import__("pathlib").Path(__file__).resolve().parent.parent / "how-it-works.svg"), "w").write(svg)
print(H, len(svg))
