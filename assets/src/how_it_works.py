"""Generate assets/how-it-works.svg: how openlens works end to end for an agent."""

from html import escape
from pathlib import Path

W, H = 1000, 930
INK, PANEL, PANEL2, LINE = "#0E1116", "#161B22", "#1C222B", "#2A313C"
TXT, MUTE, LIME = "#F0F3F6", "#8B949E", "#C8F560"
OK, NORM, RW, UN, OM = "#22C55E", "#84CC16", "#F59E0B", "#F43F5E", "#818CF8"
MONO = "ui-monospace,SFMono-Regular,Menlo,Consolas,monospace"
SANS = "ui-sans-serif,-apple-system,'Segoe UI',Inter,Helvetica,Arial,sans-serif"

out = []
add = out.append


def text(x, y, s, size=13, color=TXT, weight=400, font=SANS, anchor="start", extra=""):
    add(f'<text x="{x}" y="{y}" font-family="{font}" font-size="{size}" fill="{color}" '
        f'font-weight="{weight}" text-anchor="{anchor}" {extra}>{escape(s)}</text>')


def panel(x, y, w, h, fill=PANEL, stroke=LINE, rx=14, extra=""):
    add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" stroke="{stroke}" {extra}/>')


def chip(x, y, w, s, color=TXT, fill=PANEL2, stroke=LINE, size=12, font=MONO, h=26):
    panel(x, y, w, h, fill, stroke, 7)
    text(x + w / 2, y + h / 2 + size * 0.36, s, size, color, 500, font, "middle")


def down(x, y1, y2):
    add(f'<path d="M{x} {y1} L{x} {y2 - 3}" fill="none" stroke="{LIME}" stroke-width="2" class="flow" marker-end="url(#ah)"/>')


def right(x1, x2, y, color=MUTE):
    add(f'<path d="M{x1} {y} L{x2 - 3} {y}" fill="none" stroke="{color}" stroke-width="1.6" marker-end="url(#ahm)"/>')


add(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-labelledby="t d">')
add('<title id="t">How openlens works</title>')
add('<desc id="d">Five stages. 1 Open: a PDF or image (path or bytes) is opened with openlens.open, cached by file identity. '
    '2 Evidence: each page is read lazily, from the PDF text layer when present, otherwise OCR (RapidOCR, then Tesseract), '
    'into words with boxes and confidence, glued words split, grouped into lines with stable ids like p1:l19. '
    '3 Search: windowed fuzzy search where numbers, dates and IDs must match exactly, value equivalence, and label-aware lookup. '
    '4 Checks: check_fields, check_quotes, check_answer, check_transcription, and zoom. '
    '5 Output: a verdict pass, fix or reject with evidence page, line and box and a fix, as compact to_agent JSON, '
    'through Python, the CLI, LLM tools or the MCP server.</desc>')
add('<defs>')
add(f'<marker id="ah" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0 0L10 5L0 10z" fill="{LIME}"/></marker>')
add(f'<marker id="ahm" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M0 0L10 5L0 10z" fill="{MUTE}"/></marker>')
add('<style>.flow{stroke-dasharray:6 5;animation:dash 1.2s linear infinite}@keyframes dash{to{stroke-dashoffset:-22}}'
    '@media (prefers-reduced-motion:reduce){.flow{animation:none}}</style>')
add('</defs>')
add(f'<rect width="{W}" height="{H}" rx="18" fill="{INK}"/>')
add('<g transform="translate(30 20) scale(0.36)"><g fill="none" stroke="#F0F3F6" stroke-width="8">'
    '<circle cx="45" cy="40" r="30"/><circle cx="75" cy="40" r="30"/></g>'
    f'<path d="M60 14.02A30 30 0 0 1 60 65.98A30 30 0 0 1 60 14.02Z" fill="{LIME}"/></g>')
text(78, 41, "openlens", 20, TXT, 700)
text(184, 41, "how it works: from a document to a grounded verdict", 14, MUTE)

X0, X1 = 30, 970
LW = 190          # label column width
CX = X0 + LW      # content start


def stage(y, h, n, name, sub):
    panel(X0, y, X1 - X0, h)
    add(f'<circle cx="{X0 + 28}" cy="{y + 30}" r="12" fill="{LIME}"/>')
    text(X0 + 28, y + 35, str(n), 13, INK, 700, anchor="middle")
    text(X0 + 50, y + 35, name, 16, TXT, 700)
    for i, s in enumerate(sub):
        text(X0 + 20, y + 60 + i * 18, s, 12, MUTE)


# ---------------------------------------------------------------- 1 open
y = 64
stage(y, 92, 1, "Open", ["PDF or image,", "path or bytes"])
chip(CX, y + 20, 150, "invoice.pdf", TXT)
chip(CX, y + 52, 150, "scan.png · bytes", TXT)
right(CX + 158, CX + 200, y + 50)
chip(CX + 205, y + 33, 250, 'openlens.open(path)', LIME, h=32, size=13)
right(CX + 463, CX + 505, y + 50)
text(CX + 512, y + 45, "cached by file identity:", 13, TXT)
text(CX + 512, y + 64, "re-open is free, pages read on demand", 12, MUTE)
down(500, y + 92, y + 112)

# ---------------------------------------------------------------- 2 evidence
y = 176
stage(y, 170, 2, "Evidence", ["per page, lazily", "", "every word keeps", "its box and", "confidence"])
# two sources
panel(CX, y + 16, 300, 60, PANEL2, OK + "88", 9)
text(CX + 14, y + 39, "PDF text layer", 14, OK, 700)
text(CX + 14, y + 60, "exact, no rasterizing", 12, MUTE)
text(CX + 315, y + 51, "or", 13, MUTE, 600, anchor="middle")
panel(CX + 330, y + 16, 410, 60, PANEL2, RW + "88", 9)
text(CX + 344, y + 39, "OCR for scans and images", 14, RW, 700)
text(CX + 344, y + 60, "RapidOCR (ONNX, no torch)  →  Tesseract fallback", 12, MUTE)
down(CX + 370, y + 78, y + 98)
# pipeline row
bx = CX
for label, w in (("words + box + conf", 170), ("split OCR glue", 150), ("lines with ids", 140)):
    chip(bx, y + 100, w, label, TXT, size=12, h=28)
    if label != "lines with ids":
        right(bx + w + 4, bx + w + 30, y + 114)
    bx += w + 34
panel(bx, y + 96, 740 - (bx - CX), 64, PANEL2, LINE, 8)
text(bx + 12, y + 116, "p1:l18 Total due:", 11, MUTE, 400, MONO)
text(bx + 12, y + 134, "p1:l19 $3,750.00", 11, TXT, 600, MONO)
text(bx + 12, y + 152, "p1:l20 Please pay...", 11, MUTE, 400, MONO)
text(CX + 2, y + 150, '"Total:$3,750.00" → "Total:" "$3,750.00"', 11, MUTE, 400, MONO)
down(500, y + 170, y + 190)

# ---------------------------------------------------------------- 3 search
y = 366
stage(y, 132, 3, "Index & search", ["fuzzy where text", "is noisy, strict", "where it matters"])
cw = 240
cards = [
    ("windowed fuzzy search", "rapidfuzz over line windows", "critical tokens exact:", "numbers · dates · IDs", UN),
    ("value equivalence", "1250 = $1,250.00", "2024-03-12 =", "12 March 2024", NORM),
    ("label-aware lookup", "the value next to its label", "subtotal given as total", "→ mismatch", RW),
]
for i, (h1, a, b, c, col) in enumerate(cards):
    x = CX + i * (cw + 10)
    panel(x, y + 16, cw, 100, PANEL2, LINE, 9)
    add(f'<rect x="{x}" y="{y + 16}" width="4" height="100" rx="2" fill="{col}"/>')
    text(x + 16, y + 40, h1, 14, TXT, 700)
    text(x + 16, y + 62, a, 12, MUTE, 400, MONO if i == 1 else SANS)
    text(x + 16, y + 82, b, 12, MUTE, 400, MONO if i == 1 else SANS)
    text(x + 16, y + 100, c, 12, col, 600, MONO if i == 1 else SANS)
down(500, y + 132, y + 152)

# ---------------------------------------------------------------- 4 checks
y = 518
stage(y, 190, 4, "Checks", ["one call per", "kind of claim", "", "zoom crops and", "re-reads any spot"])
rows = [
    ("check_fields", "{label: value}", [("found", OK), ("mismatch", UN), ("missing", OM)]),
    ("check_quotes", "quoted strings", [("verbatim", OK), ("close", RW), ("absent", UN)]),
    ("check_answer", "prose → claims", [("supported", OK), ("unsupported", UN), ("+ citations", MUTE)]),
]
for i, (name, arg, outs) in enumerate(rows):
    yy = y + 16 + i * 34
    chip(CX, yy, 170, name, LIME, size=13)
    text(CX + 182, yy + 18, arg, 12, MUTE, 400, MONO)
    ox = CX + 320
    for s, col in outs:
        w = 9 * len(s) + 18
        panel(ox, yy + 3, w, 20, col + "22", col + "88", 10)
        text(ox + w / 2, yy + 17, s, 11, col, 600, MONO, "middle")
        ox += w + 8
yy = y + 16 + 3 * 34
chip(CX, yy, 170, "check_transcription", LIME, size=12)
steps = ["anchor", "moved blocks", "layout", "gap DP", "labels"]
ox = CX + 182
for j, s in enumerate(steps):
    w = 8 * len(s) + 16
    panel(ox, yy + 3, w, 20, PANEL2, LINE, 6)
    text(ox + w / 2, yy + 17, s, 11, TXT, 500, MONO, "middle")
    ox += w
    if j < len(steps) - 1:
        right(ox + 2, ox + 16, yy + 13)
        ox += 18
text(CX + 182, yy + 44, "disputed words → targeted re-read; optional witnesses (other models) vote", 12, MUTE)
chip(CX + 640, y + 16, 100, "zoom", OM, PANEL2, OM + "88", 13)
text(CX + 690, y + 60, "closer look", 11, MUTE, anchor="middle")
text(CX + 690, y + 75, "at any bbox", 11, MUTE, anchor="middle")
down(500, y + 190, y + 210)

# ---------------------------------------------------------------- 5 output
y = 728
stage(y, 182, 5, "Output", ["compact for", "agent context:", "to_agent()"])
panel(CX, y + 16, 400, 150, PANEL2, LINE, 9)
js = [('{"verdict": ', "fix", RW), ('  "total": {"status": "mismatch",', None, None),
      ('    "page_value": "$3,750.00",', None, None), ('    "evidence": {"page": 1, "line": "p1:l19",', None, None),
      ('                 "bbox": [412, 588, 506, 604]}}}', None, None)]
for i, (s, hi, col) in enumerate(js):
    s = s.replace(' ', '\u00a0') if s.startswith(' ') else s
    yy = y + 44 + i * 26
    if hi:
        text(CX + 14, yy, s, 12, TXT, 400, MONO)
        text(CX + 14 + 7.2 * len(s), yy, f'"{hi}",', 12, col, 700, MONO)
    else:
        text(CX + 14, yy, s, 12, TXT if i != 2 else OK, 400, MONO)
# verdicts
vx = CX + 420
text(vx, y + 36, "verdict", 12, MUTE, 600)
for i, (v, col, d) in enumerate((("pass", OK, "grounded, ship it"), ("fix", RW, "page_value / nearest / corrected_text"),
                                  ("reject", UN, "not on the page"))):
    yy = y + 46 + i * 26
    panel(vx, yy, 58, 20, col + "22", col, 10)
    text(vx + 29, yy + 14, v, 11, col, 700, MONO, "middle")
    text(vx + 68, yy + 14, d, 11, MUTE, 400, MONO if i == 1 else SANS)
text(vx, y + 150, "Python · CLI (JSON when piped, exit 0/1/2)", 12, TXT, 500)
text(vx, y + 167, "tools for any LLM API · MCP server", 12, TXT, 500)

add("</svg>")
dst = Path(__file__).resolve().parent.parent / "how-it-works.svg"
dst.write_text("\n".join(out) + "\n")
print("wrote", dst)
