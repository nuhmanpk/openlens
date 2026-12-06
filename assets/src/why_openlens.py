"""Generate assets/why-openlens.svg: 16:9, 9 scenes x 10 s, same frame as how-it-works.svg.

All numbers come from bench/run.py, bench/compare.py and the install/import measurements.
"""

from html import escape

FW, FH = 1280, 720
INK, PANEL, PANEL2, LINE = "#0E1116", "#161B22", "#1C222B", "#2A313C"
TXT, MUTE, LIME = "#F0F3F6", "#8B949E", "#C8F560"
OK, NORM, RW, UN, OM = "#22C55E", "#84CC16", "#F59E0B", "#F43F5E", "#818CF8"
MONO = "ui-monospace,SFMono-Regular,Menlo,Consolas,monospace"
SANS = "ui-sans-serif,-apple-system,'Segoe UI',Inter,Helvetica,Arial,sans-serif"
SCENE, N = 10.0, 9
TOTAL = SCENE * N
LABELS = ["Problem", "Blind spot", "Accuracy", "Trust", "Speed", "Size", "Strict", "Fair", "Use it"]

out = []


def add(s):
    out.append(s)


def text(x, y, s, size=14, color=TXT, weight=400, font=SANS, anchor="start", extra=""):
    add(f'<text x="{x}" y="{y}" font-family="{font}" font-size="{size}" fill="{color}" font-weight="{weight}" '
        f'text-anchor="{anchor}" {extra}>{escape(str(s))}</text>')


def panel(x, y, w, h, fill=PANEL, stroke=LINE, rx=14):
    add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" stroke="{stroke}"/>')


def chip(x, y, s, color=TXT, stroke=LINE, fill=PANEL2, size=14):
    w = len(s) * 8.4 * size / 14 + 16
    add(f'<rect x="{x}" y="{y}" width="{w:.1f}" height="28" rx="7" fill="{fill}" stroke="{stroke}" stroke-width="1.3"/>')
    add(f'<text x="{x + 8}" y="{y + 19}" font-family="{MONO}" font-size="{size}" fill="{color}">{escape(s)}</text>')
    return w


def scene(k, title, caption):
    if k:
        add("</g>")
    add(f'<g class="scene" style="animation-delay:{k * SCENE:.1f}s">')
    text(64, 132, title, 34, TXT, 700)
    text(64, 164, caption, 17, MUTE)


def bars(x, y, rows, maxv, w=760, unit="", fmt="{:.3f}", h=34, gap=16, best_low=False):
    """Horizontal bar chart. rows: (label, value, highlight). Bars grow in when the scene starts."""
    for i, (lab, v, hi) in enumerate(rows):
        yy = y + i * (h + gap)
        text(x, yy + h / 2 + 5, lab, 15, TXT if hi else MUTE, 700 if hi else 400, MONO)
        bx = x + 200
        add(f'<rect x="{bx}" y="{yy}" width="{w}" height="{h}" rx="6" fill="{PANEL2}"/>')
        bw = max(3, w * v / maxv)
        col = LIME if hi else "#3A4250"
        add(f'<rect class="grow" x="{bx}" y="{yy}" width="{bw:.1f}" height="{h}" rx="6" fill="{col}"/>')
        label = fmt.format(v) + unit
        text(bx + bw + 10, yy + h / 2 + 5, label, 15, LIME if hi else TXT, 700 if hi else 400, MONO)


# ------------------------------------------------------------------ 1 problem
scene(0, "Vision models make errors that look right", "They don't output garbage. They output something plausible.")
panel(64, 200, 540, 380, fill="#FBFBF8", stroke="#FBFBF8")
text(88, 236, "printed on the page", 13, "#666", 600, MONO)
page = ["Widget recieve   3   $1,250.00", "Bolt M8          9      $12.00", "Please pay within 30 days."]
for i, s in enumerate(page):
    text(88, 290 + i * 54, s, 20, "#111", 400, MONO)
panel(676, 200, 540, 380)
text(700, 236, "what the model wrote", 13, MUTE, 600, MONO)
model = [("Widget ", None), ("receive", RW), ("   3   ", None), ("$1,520.00", UN)]
xx = 700
for s, col in model:
    w = len(s) * 12.05
    if col:
        add(f'<rect x="{xx - 3}" y="{266}" width="{w + 6}" height="34" rx="5" fill="{col}" fill-opacity=".18"/>')
    text(xx, 290, s, 20, col or TXT, 600 if col else 400, MONO)
    xx += w
text(700, 344, "Bolt M8          9      $12.00", 20, TXT, 400, MONO)
add(f'<rect x="697" y="374" width="{len("Thank you for your business!") * 12.05 + 6}" height="34" rx="5" fill="{UN}" fill-opacity=".18"/>')
text(700, 398, "Thank you for your business!", 20, UN, 600, MONO)
for i, (s, col) in enumerate([("autocorrected a real typo", RW), ("changed an amount", UN), ("invented a line, dropped one", UN)]):
    add(f'<circle cx="712" cy="{466 + i * 34}" r="6" fill="{col}"/>')
    text(728, 471 + i * 34, s, 16, TXT)

# ------------------------------------------------------------------ 2 blind spot
scene(1, "The usual checks don't see it", "Error rates average the damage away. LLM judges share the same blind spots.")
panel(64, 200, 540, 380)
text(96, 250, "example: character error rate", 16, MUTE, 600, MONO)
text(96, 340, "2.1%", 88, OK, 800)
text(96, 384, "“looks great”", 22, OK, 600)
text(96, 450, "1 wrong digit in 1,000 characters", 16, MUTE)
text(96, 476, "= a payment of $1,520 instead of $1,250", 16, UN, 600)
panel(676, 200, 540, 380)
text(708, 250, "ask another LLM to judge", 16, MUTE, 600, MONO)
for i, (a, b) in enumerate([("model A", "recieve → receive"), ("judge B", "“that's correct”")]):
    yy = 290 + i * 80
    add(f'<rect x="708" y="{yy}" width="476" height="56" rx="10" fill="{PANEL2}" stroke="{LINE}"/>')
    text(728, yy + 35, a, 16, MUTE, 600, MONO)
    text(840, yy + 35, b, 18, TXT, 400, MONO)
text(708, 480, "Both were trained to fix typos.", 17, TXT)
text(708, 508, "The judge agrees with the mistake.", 17, UN, 600)

# ------------------------------------------------------------------ 3 accuracy
scene(2, "Catches the errors others miss", "F1 on degraded scans with planted VLM errors (same tokens, same OCR, same ground truth).")
bars(96, 214, [("openlens", 0.998, True), ("llmground", 0.829, False), ("in-page check", 0.772, False),
               ("difflib", 0.668, False), ("jiwer", 0.580, False), ("paperpin", 0.161, False)], 1.0)
text(96, 548, "bench/compare.py --ocr · invoices, papers, forms, statements", 13, MUTE, 400, MONO)

# ------------------------------------------------------------------ 4 trust
scene(3, "Alerts you can trust", "Share of correct words wrongly flagged on scans. Every false alarm costs a human review.")
bars(96, 214, [("openlens", 0.0, True), ("llmground", 0.30, False), ("in-page check", 2.01, False),
               ("difflib", 7.98, False), ("jiwer", 11.63, False), ("paperpin", 35.36, False)], 36.0, unit="%", fmt="{:.2f}")
text(96, 548, "0 false alarms in 4,451 correct words · OCR noise is told apart from model changes", 13, LIME, 600, MONO)

# ------------------------------------------------------------------ 5 speed
scene(4, "Fast enough to check every page", "Milliseconds per page on text-layer PDFs, end to end. Lower is better.")
bars(96, 230, [("openlens", 14.6, True), ("llmground", 21.6, False), ("paperpin", 128.6, False)], 130.0,
     unit=" ms", fmt="{:.1f}", h=44, gap=24)
for i, (big, small) in enumerate([("~2 ms", "to align a page"), ("50,000+", "tokens per second, one core")]):
    x = 96 + i * 420
    text(x, 486, big, 44, LIME, 800)
    text(x, 516, small, 16, MUTE)

# ------------------------------------------------------------------ 6 size
scene(5, "Small enough to put anywhere", "No torch, no numpy, no GPU. Hugging Face models only if you ask for them.")
bars(96, 220, [("openlens", 17, True), ("paperpin", 35, False), ("paperpin+OCR", 239, False)], 240, unit=" MB", fmt="{:.0f}",
     h=40, gap=20)
for i, (big, small) in enumerate([("2", "core dependencies"), ("~70 ms", "import time"), ("17 MB", "full core install")]):
    x = 96 + i * 340
    text(x, 470, big, 44, LIME, 800)
    text(x, 500, small, 16, MUTE)
text(96, 548, "llmground is smaller (0.1 MB) but only matches field strings: no layout, no OCR, no page boxes", 13, MUTE, 400, MONO)

# ------------------------------------------------------------------ 7 strict
scene(6, "Strict where a mistake costs money", "Numbers, dates, amounts, IDs, emails and URLs must match exactly.")
panel(64, 200, 560, 380)
pairs = [("$1,250.00", "$1,520.00"), ("INV-0042", "INV-0024"), ("12/03/2024", "12/08/2024")]
for i, (a, b) in enumerate(pairs):
    yy = 240 + i * 92
    chip(96, yy, a, size=17)
    text(270, yy + 20, "vs", 15, MUTE, 400, MONO)
    chip(310, yy, b, color=RW, stroke=RW, size=17)
    text(96, yy + 56, "rewritten · critical", 13, RW, 700, MONO)
text(660, 236, "autocorrected typos caught (text-layer PDFs)", 15, MUTE, 600, MONO)
for i, (lab, v, hi) in enumerate([("openlens", 100, True), ("llmground", 62, False), ("paperpin", 61, False)]):
    yy = 260 + i * 70
    text(660, yy + 30, lab, 15, TXT if hi else MUTE, 700 if hi else 400, MONO)
    add(f'<rect x="800" y="{yy + 10}" width="380" height="30" rx="6" fill="{PANEL2}"/>')
    add(f'<rect class="grow" x="800" y="{yy + 10}" width="{380 * v / 100}" height="30" rx="6" fill="{LIME if hi else "#3A4250"}"/>')
    text(800 + 380 * v / 100 - 8, yy + 31, f"{v}%", 14, INK if hi else TXT, 700, MONO, "end")
text(660, 500, "Changed numbers caught: 100%", 18, LIME, 700)

# ------------------------------------------------------------------ 8 fair
scene(7, "Fair to the model", "Formatting and OCR quirks are not errors. Only real changes are.")
items = ["UPPER / lower case", "“smart” vs \"plain\" quotes", "ﬁ ligatures", "exam-\\nple hyphenation",
         "can not / cannot", "**markdown** | tables |", "<b>html</b>", "0/O  1/l  rn/m  OCR look-alikes",
         "columns in any order", "tables read by column"]
for i, s in enumerate(items):
    col, row = i % 2, i // 2
    x, y = 96 + col * 560, 214 + row * 64
    add(f'<rect x="{x}" y="{y}" width="520" height="48" rx="10" fill="{PANEL2}" stroke="{LINE}"/>')
    add(f'<path d="M{x + 20} {y + 25} l7 7 l14 -15" fill="none" stroke="{OK}" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>')
    text(x + 56, y + 30, s, 16, TXT, 400, MONO)
text(96, 560, "text-layer PDFs: precision 1.000 · recall 1.000", 14, LIME, 600, MONO)

# ------------------------------------------------------------------ 9 use it
scene(8, "Three lines to start", "Python, CLI or CI gate. Works with any model's output.")
panel(64, 200, 560, 360, fill=INK)
code = [("$ ", MUTE), ("pip install openlens", TXT)]
text(92, 244, "$ pip install \"openlens[pdf,tesseract]\"", 16, TXT, 400, MONO)
py = ["import openlens", "", "report = openlens.verify(", "    \"invoice.pdf\", vlm_output)", "",
      "report.score      # 0.998", "report.issues     # what & where", "report.to_html(\"report.html\")"]
for i, s in enumerate(py):
    text(92, 296 + i * 30, s, 16, LIME if s.startswith("report.score") else TXT, 400, MONO)
panel(656, 200, 560, 170, fill=INK)
text(684, 244, "# CI: fail the build on bad OCR", 15, MUTE, 400, MONO)
text(684, 282, "$ openlens verify doc.pdf \\", 16, TXT, 400, MONO)
text(684, 310, "    -t out.md --min-score 0.97", 16, TXT, 400, MONO)
text(684, 346, "exit 1  →  build stopped", 16, UN, 700, MONO)
panel(656, 390, 560, 170)
text(684, 432, "github.com/nuhmanpk/openlens", 18, TXT, 700, MONO)
text(684, 464, "MIT · Python 3.9+ · llms.txt for AI agents", 15, MUTE, 400, MONO)
add(f'<g transform="translate(1100 470) scale(0.9)"><circle cx="45" cy="40" r="30" fill="none" stroke="{TXT}" stroke-width="8"/>'
    f'<circle cx="75" cy="40" r="30" fill="none" stroke="{TXT}" stroke-width="8"/>'
    f'<path class="pulse" d="M60 14.02A30 30 0 0 1 60 65.98A30 30 0 0 1 60 14.02Z" fill="{LIME}"/></g>')
add("</g>")

# ------------------------------------------------------------------ frame chrome (same as how-it-works)
chrome = [f'<rect width="{FW}" height="{FH}" fill="{INK}"/>',
          f'<g transform="translate(40 26) scale(0.42)"><circle cx="45" cy="40" r="30" fill="none" stroke="{TXT}" stroke-width="9"/>'
          f'<circle cx="75" cy="40" r="30" fill="none" stroke="{TXT}" stroke-width="9"/>'
          f'<path class="pulse" d="M60 14.02A30 30 0 0 1 60 65.98A30 30 0 0 1 60 14.02Z" fill="{LIME}"/></g>',
          f'<text x="98" y="52" font-family="{SANS}" font-size="20" font-weight="700" fill="{TXT}">Why openlens</text>']
for k in range(N):
    chrome.append(f'<text class="tick" style="animation-delay:{k * SCENE:.1f}s" x="{FW - 40}" y="52" font-family="{MONO}" '
                  f'font-size="15" fill="{MUTE}" text-anchor="end">scene <tspan fill="{LIME}" font-weight="700">{k + 1}</tspan> / {N}</text>')
chrome.append(f'<line x1="40" y1="76" x2="{FW - 40}" y2="76" stroke="{LINE}"/>')
sx0, sx1, sy = 120, FW - 120, 664
chrome.append(f'<line x1="{sx0}" y1="{sy}" x2="{sx1}" y2="{sy}" stroke="{LINE}" stroke-width="3" stroke-linecap="round"/>')
chrome.append(f'<line class="progress" x1="{sx0}" y1="{sy}" x2="{sx1}" y2="{sy}" stroke="{LIME}" stroke-width="3" '
              f'stroke-linecap="round" pathLength="1" stroke-dasharray="1 1"/>')
for k, lab in enumerate(LABELS):
    x = sx0 + (sx1 - sx0) * k / (N - 1)
    d = f'style="animation-delay:{k * SCENE:.1f}s"'
    chrome += [f'<circle cx="{x}" cy="{sy}" r="7" fill="{PANEL2}" stroke="{LINE}" stroke-width="2"/>',
               f'<circle class="tick" {d} cx="{x}" cy="{sy}" r="9" fill="{LIME}"/>',
               f'<text x="{x}" y="{sy + 30}" font-family="{MONO}" font-size="12" fill="{MUTE}" text-anchor="middle">{lab}</text>',
               f'<text class="tick" {d} x="{x}" y="{sy + 30}" font-family="{MONO}" font-size="12" fill="{LIME}" font-weight="700" text-anchor="middle">{lab}</text>',
               f'<rect class="tick" {d} x="{x - 30}" y="{sy + 36}" width="60" height="2" fill="{LIME}"/>']

p = lambda v: f"{100 * v / TOTAL:.3f}%"  # noqa: E731
style = f"""<style>
text{{white-space:pre}}
.scene{{opacity:0;animation:scene {TOTAL}s linear infinite}}
@keyframes scene{{0%{{opacity:0;transform:translateX(60px)}}{p(0.6)}{{opacity:1;transform:none}}{p(SCENE - 0.5)}{{opacity:1;transform:none}}{p(SCENE)}{{opacity:0;transform:translateX(-60px)}}100%{{opacity:0;transform:translateX(-60px)}}}}
.tick{{opacity:0;animation:tick {TOTAL}s step-end infinite}}
@keyframes tick{{0%{{opacity:1}}{p(SCENE)}{{opacity:0}}100%{{opacity:0}}}}
.progress{{stroke-dashoffset:1;animation:progress {TOTAL}s linear infinite}}
@keyframes progress{{from{{stroke-dashoffset:1}}to{{stroke-dashoffset:0}}}}
.grow{{transform-box:fill-box;transform-origin:left center;animation:grow {TOTAL}s ease-out infinite;animation-delay:inherit}}
.scene .grow{{animation-delay:0s}}
@keyframes grow{{0%{{transform:scaleX(0)}}{p(1.2)}{{transform:scaleX(1)}}100%{{transform:scaleX(1)}}}}
.pulse{{animation:pulse 2.4s ease-in-out infinite;transform-origin:60px 40px}}
@keyframes pulse{{0%,100%{{opacity:1}}50%{{opacity:.55}}}}
@media (prefers-reduced-motion:reduce){{.progress,.grow,.pulse{{animation:none}}}}
</style>"""

body = "".join(out)
# bars grow with their scene: give each scene's bars the scene's delay
for k in range(N):
    marker = f'<g class="scene" style="animation-delay:{k * SCENE:.1f}s">'
    head, sep, tail = body.partition(marker)
    end = tail.find('<g class="scene"')
    seg = tail if end == -1 else tail[:end]
    seg2 = seg.replace('class="grow"', f'class="grow" style="animation-delay:{k * SCENE:.1f}s"')
    body = head + sep + seg2 + ("" if end == -1 else tail[end:])
style = style.replace(".scene .grow{{animation-delay:0s}}\n", "").replace(".scene .grow{animation-delay:0s}\n", "")

svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {FW} {FH}" width="{FW}" height="{FH}" role="img" '
       f'aria-labelledby="t d"><title id="t">Why openlens</title><desc id="d">Nine scenes: the problem, why usual checks miss it, '
       f'accuracy, false alarms, speed, size, strictness on critical values, fairness to the model, and how to start.</desc>'
       + style + "".join(chrome) + body + "</svg>")
open(str(__import__("pathlib").Path(__file__).resolve().parent.parent / "why-openlens.svg"), "w").write(svg)
print(len(svg))
