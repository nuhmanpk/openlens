"""Generate assets/why-openlens.svg: before/after and real benchmark numbers (README ## Benchmarks)."""

from html import escape
from pathlib import Path

W, H = 1000, 592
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
add('<title id="t">Why openlens</title>')
add('<desc id="d">Without openlens an agent ships a total of $3,570.00 that a substring check cannot judge. With openlens, '
    'check_fields returns fix: the page says $3,750.00 at p1:l19. Benchmarks: field checks on text-layer PDFs 99.1% versus 51.5% '
    'for a substring baseline; error detection precision and recall 1.000 / 1.000 versus 0.715 / 0.740 with 206 false alarms; '
    'normalized dates and money 100% versus 0 to 47%; wrong-row swaps caught 100% versus 0%; scans 98.9% with RapidOCR and 98.6% with Tesseract; '
    'open and read 3 ms, check_fields 2 ms, check_answer 2 ms, first OCR about 1.5 s then cached; to_agent output 3x smaller for fields '
    'and 18x smaller for transcription; 2 core dependencies, import under 100 ms, local, no API keys.</desc>')
add('<defs><style>.bar{animation:grow 1.6s ease-out both;transform-box:fill-box;transform-origin:left}'
    '@keyframes grow{from{transform:scaleX(0)}}@media (prefers-reduced-motion:reduce){.bar{animation:none}}</style></defs>')
add(f'<rect width="{W}" height="{H}" rx="18" fill="{INK}"/>')
add('<g transform="translate(30 20) scale(0.36)"><g fill="none" stroke="#F0F3F6" stroke-width="8">'
    '<circle cx="45" cy="40" r="30"/><circle cx="75" cy="40" r="30"/></g>'
    f'<path d="M60 14.02A30 30 0 0 1 60 65.98A30 30 0 0 1 60 14.02Z" fill="{LIME}"/></g>')
text(78, 41, "openlens", 20, TXT, 700)
text(184, 41, "why: the same agent, with and without a grounded check", 14, MUTE)

# ------------------------------------------------ before / after
def side(x, title, col, lines, verdict, vcol, vtext):
    panel(x, 64, 455, 190, PANEL, col + "66")
    text(x + 20, 94, title, 16, col, 700)
    for i, (s, c) in enumerate(lines):
        text(x + 20, 126 + i * 24, s, 13, c, 400, MONO)
    panel(x + 20, 196, 415, 40, vcol + "1A", vcol, 8)
    text(x + 36, 222, vtext, 14, vcol, 700, MONO)

side(30, "without openlens", UN,
     [('agent: total = "$3,570.00"', TXT), ('no check, or: value in page_text?', MUTE), ('→ no page value, no line, no fix', MUTE)],
     None, UN, 'ships "$3,570.00"  (page says $3,750.00)')
side(515, "with openlens", LIME,
     [('check_fields({"total": "$3,570.00"})', LIME), ('verdict: fix   status: mismatch', RW), ('page_value: $3,750.00 at p1:l19', TXT)],
     None, OK, 'ships "$3,750.00" [p1:l19]  ✓ pass')

# ------------------------------------------------ accuracy bars
panel(30, 272, 570, 270)
text(50, 302, "accuracy", 16, TXT, 700)
text(140, 302, "1,620 cases · baseline raised 206 false alarms", 12, MUTE)
BX, BW = 240, 280
rows = [
    ("check_fields, text PDFs", 99.1, "99.1%", 51.5, "51.5%"),
    ("normalized dates / money", 100, "100%", 47, "0–47%"),
    ("wrong-row swaps caught", 100, "100%", 0, "0%"),
    ("error-detection recall", 100, "1.000", 74, "0.740"),
    ("error-detection precision", 100, "1.000", 71.5, "0.715"),
]
for i, (lab, a, at, b, bt) in enumerate(rows):
    y = 334 + i * 36
    text(50, y + 12, lab, 13, TXT)
    add(f'<rect x="{BX}" y="{y}" width="{BW}" height="9" rx="4" fill="{PANEL2}"/>')
    add(f'<rect x="{BX}" y="{y}" width="{BW * a / 100:.1f}" height="9" rx="4" fill="{LIME}"/>')
    add(f'<rect x="{BX}" y="{y + 12}" width="{BW}" height="9" rx="4" fill="{PANEL2}"/>')
    if b:
        add(f'<rect x="{BX}" y="{y + 12}" width="{BW * b / 100:.1f}" height="9" rx="4" fill="{MUTE}"/>')
    text(BX + BW + 10, y + 9, at, 11, LIME, 700, MONO)
    text(BX + BW + 10, y + 21, bt, 11, MUTE, 400, MONO)
add(f'<rect x="50" y="516" width="10" height="10" rx="2" fill="{LIME}"/>')
text(66, 525, "openlens", 12, TXT)
add(f'<rect x="140" y="516" width="10" height="10" rx="2" fill="{MUTE}"/>')
text(156, 525, "substring baseline", 12, MUTE)
text(585, 525, "scans: 98.9% RapidOCR · 98.6% Tesseract", 12, TXT, 500, anchor="end")

# ------------------------------------------------ stat tiles
tiles = [
    ("~3 ms", "open + read a text PDF", "no rasterizing"),
    ("~2 ms", "check_fields / check_answer", "first OCR ~1.5 s, then cached"),
    ("18×", "smaller to_agent() (fields 3×)", "~310 vs ~5,500 tokens"),
    ("2 deps", "pillow + rapidfuzz", "import <100 ms · no torch"),
]
for i, (big, a, b) in enumerate(tiles):
    x, y = 615 + (i % 2) * 180, 272 + (i // 2) * 139
    panel(x, y, 175, 131)
    text(x + 16, y + 44, big, 26, LIME, 800)
    text(x + 16, y + 74, a, 11, TXT, 600)
    text(x + 16, y + 94, b, 10, MUTE)
text(W / 2, 572, "local · nothing leaves your machine · no API keys", 13, MUTE, 500, anchor="middle")

add("</svg>")
dst = Path(__file__).resolve().parent.parent / "why-openlens.svg"
dst.write_text("\n".join(out) + "\n")
print("wrote", dst)
