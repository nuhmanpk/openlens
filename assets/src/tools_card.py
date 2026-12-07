"""Generate assets/tools.svg: the eight openlens tools, each with one input -> output example."""

from html import escape
from pathlib import Path

INK, PANEL, PANEL2, LINE = "#0E1116", "#161B22", "#1C222B", "#2A313C"
TXT, MUTE, LIME = "#F0F3F6", "#8B949E", "#C8F560"
OK, NORM, RW, UN, OM = "#22C55E", "#84CC16", "#F59E0B", "#F43F5E", "#818CF8"
MONO = "ui-monospace,SFMono-Regular,Menlo,Consolas,monospace"
SANS = "ui-sans-serif,-apple-system,'Segoe UI',Inter,Helvetica,Arial,sans-serif"

# (name, what, input, [(output text, color), ...])
TOOLS = [
    ("read_document", "page text with citable line ids", 'read_document("invoice.pdf")',
     [("[p1:l18] Total due:  [p1:l19] $3,750.00", TXT)]),
    ("find_text", "locate a phrase on the page", 'find_text("Total due")',
     [("page 1 · p1:l18 · bbox · score 1.0", TXT)]),
    ("check_fields", "verify extracted key/values", 'check_fields({"total": "$3,570.00"})',
     [("fix", RW), ("page says $3,750.00 [p1:l19]", TXT)]),
    ("check_quotes", "are these quotes really there?", 'check_quotes(["...within 60 days"])',
     [("close", NORM), ('quote "60" / page "30"', TXT)]),
    ("check_answer", "ground every claim in an answer", 'check_answer("The total is $3,570.00...")',
     [("unsupported", UN), ("closest $3,750.00 [p1:l19]", TXT)]),
    ("check_transcription", "audit a VLM's markdown word by word", "check_transcription(vlm_markdown)",
     [("pass | fix | reject", LIME), ("+ corrected_text", TXT)]),
    ("zoom", "upscaled crop, re-read", 'zoom(line="p1:l19")',
     [("crop.png + re-read text", TXT)]),
    ("detect_objects", "find marks (optional extra)", 'detect_objects(["signature", "stamp"])',
     [("boxes: signature p1 [..], stamp p1 [..]", TXT)]),
]

W, COLS, CW_, CH, GAP, TOP, M = 1000, 2, 459, 112, 22, 92, 30
rows = (len(TOOLS) + COLS - 1) // COLS
H = TOP + rows * CH + (rows - 1) * GAP + M - 20

out = []
add = out.append


def text(x, y, s, size=13, color=TXT, weight=400, font=SANS, anchor="start"):
    add(f'<text x="{x}" y="{y}" font-family="{font}" font-size="{size}" fill="{color}" '
        f'font-weight="{weight}" text-anchor="{anchor}">{escape(s)}</text>')


add(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-labelledby="t">')
add('<title id="t">openlens tools: read_document, find_text, check_fields, check_quotes, check_answer, '
    'check_transcription, zoom, detect_objects</title>')
add(f'<rect width="{W}" height="{H}" rx="18" fill="{INK}"/>')
text(M, 46, "Eight tools", 22, TXT, 700)
text(M + 132, 46, "same names in MCP, CLI and Python · verdicts: pass / fix / reject", 14, MUTE)

for i, (name, what, inp, outs) in enumerate(TOOLS):
    x = M + (i % COLS) * (CW_ + GAP)
    y = TOP + (i // COLS) * (CH + GAP) - 20
    add(f'<rect x="{x}" y="{y}" width="{CW_}" height="{CH}" rx="12" fill="{PANEL}" stroke="{LINE}"/>')
    text(x + 18, y + 28, name, 15, LIME, 700, MONO)
    text(x + 18 + len(name) * 9.1 + 12, y + 28, what, 12.5, MUTE)
    add(f'<rect x="{x + 12}" y="{y + 42}" width="{CW_ - 24}" height="26" rx="6" fill="{PANEL2}"/>')
    text(x + 22, y + 60, inp, 12.5, TXT, 400, MONO)
    ox = x + 22
    text(ox, y + 94, "→", 14, MUTE, 400, MONO)
    ox += 22
    for s, c in outs:
        if c != TXT:
            w = len(s) * 7.6 + 12
            add(f'<rect x="{ox}" y="{y + 79}" width="{w:.1f}" height="21" rx="5" fill="{c}" fill-opacity=".16" stroke="{c}"/>')
            text(ox + 6, y + 94, s, 12.5, c, 700, MONO)
            ox += w + 10
        else:
            text(ox, y + 94, s, 12.5, TXT, 400, MONO)
            ox += len(s) * 7.6 + 10

add("</svg>")
dst = Path(__file__).resolve().parent.parent / "tools.svg"
dst.write_text("\n".join(out) + "\n")
print("wrote", dst)
