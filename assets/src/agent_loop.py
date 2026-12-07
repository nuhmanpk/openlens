"""Generate assets/agent-loop.svg: the README hero (agent <-> openlens <-> page loop)."""

from html import escape
from pathlib import Path

W, H = 1000, 500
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


def arrow(d, color, cls="flow"):
    add(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="2" class="{cls}" marker-end="url(#ah-{color[1:]})"/>')


def step(x, y, n, color=LIME):
    add(f'<circle cx="{x}" cy="{y}" r="11" fill="{color}"/>')
    text(x, y + 4.5, str(n), 12, INK, 700, anchor="middle")


add(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-labelledby="t d">')
add('<title id="t">openlens: grounded document vision for AI agents</title>')
add('<desc id="d">An agent extracts a total of $3,570.00 and calls openlens check_fields. openlens reads the '
    'invoice page, finds $3,750.00 at line p1:l19 next to the Total due label, and returns verdict fix. '
    'The agent corrects the value and the re-check passes.</desc>')
add('<defs>')
for c in (MUTE, RW, OK, LIME):
    add(f'<marker id="ah-{c[1:]}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
        f'<path d="M0 0L10 5L0 10z" fill="{c}"/></marker>')
add('<style>'
    '.flow{stroke-dasharray:6 5;animation:dash 1.2s linear infinite}'
    '@keyframes dash{to{stroke-dashoffset:-22}}'
    '.pulse{animation:pulse 2.4s ease-in-out infinite;transform-origin:center;transform-box:fill-box}'
    '@keyframes pulse{0%,100%{stroke-opacity:1;stroke-width:2.5}50%{stroke-opacity:.45;stroke-width:4}}'
    '.glow{animation:glow 2.4s ease-in-out infinite}'
    '@keyframes glow{0%,100%{opacity:.22}50%{opacity:.10}}'
    '@media (prefers-reduced-motion:reduce){.flow,.pulse,.glow{animation:none}}'
    '</style>')
add('</defs>')
add(f'<rect width="{W}" height="{H}" rx="18" fill="{INK}"/>')

# header with mark
add('<g transform="translate(30 20) scale(0.36)"><g fill="none" stroke="#F0F3F6" stroke-width="8">'
    '<circle cx="45" cy="40" r="30"/><circle cx="75" cy="40" r="30"/></g>'
    f'<path d="M60 14.02A30 30 0 0 1 60 65.98A30 30 0 0 1 60 14.02Z" fill="{LIME}"/></g>')
text(78, 41, "openlens", 20, TXT, 700)
text(184, 41, "every answer points back to the page", 14, MUTE)

# ---------------------------------------------------------------- column 1: agent
AX, AY, AW, AH = 30, 70, 290, 400
panel(AX, AY, AW, AH)
text(AX + 20, AY + 32, "Agent", 17, TXT, 700)
text(AX + 78, AY + 32, "(any LLM / VLM)", 13, MUTE)

step(AX + 30, AY + 70, 1)
text(AX + 50, AY + 75, "extracts from invoice.pdf", 13, MUTE)
panel(AX + 20, AY + 88, AW - 40, 34, PANEL2, LINE, 8)
text(AX + 32, AY + 110, 'total: "$3,570.00"', 14, UN, 600, MONO)

step(AX + 30, AY + 150, 2)
text(AX + 50, AY + 155, "asks openlens to check it", 13, MUTE)
panel(AX + 20, AY + 168, AW - 40, 34, PANEL2, LINE, 8)
text(AX + 32, AY + 190, "check_fields({total})", 13, LIME, 500, MONO)

step(AX + 30, AY + 236, 4, RW)
text(AX + 50, AY + 241, "corrects, cites the line", 13, MUTE)
panel(AX + 20, AY + 254, AW - 40, 34, PANEL2, LINE, 8)
text(AX + 32, AY + 276, 'total: "$3,750.00" [p1:l19]', 13, TXT, 500, MONO)

step(AX + 30, AY + 322, 5, OK)
text(AX + 50, AY + 327, "re-checks against the page", 13, MUTE)
panel(AX + 20, AY + 340, AW - 40, 38, "#12261A", OK, 8)
text(AX + 34, AY + 364, "pass", 15, OK, 700, MONO)
text(AX + 80, AY + 364, "grounded at p1:l19", 13, TXT, 400, MONO)

# ---------------------------------------------------------------- column 2: openlens
OX, OY, OW, OH = 360, 70, 260, 400
panel(OX, OY, OW, OH, PANEL, LIME + "55")
text(OX + 20, OY + 32, "openlens tools", 17, TXT, 700)
text(OX + 20, OY + 52, "MCP · CLI · Python · local", 12, MUTE)
tools = ["read_document", "find_text", "check_fields", "check_quotes", "check_answer",
         "check_transcription", "zoom", "detect_objects"]
ty = OY + 70
for i, t in enumerate(tools):
    col, row = i % 2, i // 2
    x, yy = OX + 16 + col * 118, ty + row * 30
    hot = t == "check_fields"
    w = 112
    add(f'<rect x="{x}" y="{yy}" width="{w}" height="24" rx="6" fill="{LIME if hot else PANEL2}" stroke="{LIME if hot else LINE}"/>')
    size = 10 if len(t) > 16 else 12
    text(x + w / 2, yy + 16, t, size, INK if hot else TXT, 600 if hot else 400, MONO, "middle")

step(OX + 30, OY + 210, 3, RW)
text(OX + 50, OY + 215, "verdict, with evidence", 13, MUTE)
panel(OX + 16, OY + 228, OW - 32, 150, "#2A1F0B", RW, 10)
vx, vy = OX + 30, OY + 254
text(vx, vy, "total", 13, MUTE, 400, MONO)
add(f'<rect x="{vx + 50}" y="{vy - 15}" width="40" height="20" rx="5" fill="{RW}"/>')
text(vx + 70, vy, "fix", 13, INK, 700, MONO, "middle")
text(vx, vy + 28, "page says", 13, MUTE, 400, MONO)
text(vx, vy + 50, "$3,750.00  [p1:l19]", 15, TXT, 700, MONO)
text(vx, vy + 76, 'next to "Total due:"', 12, MUTE, 400, MONO)
text(vx, vy + 98, "bbox [412,603,538,627]", 12, MUTE, 400, MONO)

# ---------------------------------------------------------------- column 3: page
PX, PY, PW, PH = 660, 70, 310, 400
add(f'<rect x="{PX}" y="{PY}" width="{PW}" height="{PH}" rx="10" fill="#FBFBF8"/>')
dark, grey = "#1F2328", "#9AA1AA"
text(PX + 22, PY + 38, "INVOICE", 18, dark, 800)
text(PX + PW - 22, PY + 38, "INV-2024-0042", 11, grey, 400, MONO, "end")
rows = [("p1:l4", "Date: 12 March 2024"), ("p1:l5", "Bill to: Acme Corporation")]
yy = PY + 70
for lid, s in rows:
    text(PX + 22, yy, lid, 10, grey, 400, MONO)
    text(PX + 72, yy, s, 12, dark)
    yy += 22
add(f'<line x1="{PX + 22}" y1="{PY + 130}" x2="{PX + PW - 22}" y2="{PY + 130}" stroke="#D0D4D9"/>')
items = [("p1:l11", "Design work", "$2,400.00"), ("p1:l14", "Hosting (12 mo)", "$900.00"),
         ("p1:l16", "Support", "$450.00")]
yy = PY + 158
for lid, a, b in items:
    text(PX + 22, yy, lid, 10, grey, 400, MONO)
    text(PX + 72, yy, a, 12, dark)
    text(PX + PW - 22, yy, b, 12, dark, 400, MONO, "end")
    yy += 26
add(f'<line x1="{PX + 22}" y1="{PY + 236}" x2="{PX + PW - 22}" y2="{PY + 236}" stroke="#D0D4D9"/>')
text(PX + 22, PY + 268, "p1:l18", 10, grey, 400, MONO)
text(PX + 72, PY + 268, "Total due:", 14, dark, 700)
text(PX + 22, PY + 300, "p1:l19", 10, grey, 400, MONO)
# highlight box
hx, hy, hw, hh = PX + 66, PY + 280, 128, 30
add(f'<rect x="{hx}" y="{hy}" width="{hw}" height="{hh}" rx="4" fill="{LIME}" class="glow" opacity=".22"/>')
add(f'<rect x="{hx}" y="{hy}" width="{hw}" height="{hh}" rx="4" fill="none" stroke="#5E8C00" stroke-width="2.5" class="pulse"/>')
text(PX + 72, PY + 301, "$3,750.00", 18, dark, 800, MONO)
text(PX + 22, PY + 336, "p1:l20", 10, grey, 400, MONO)
text(PX + 72, PY + 336, "Please pay within 30 days.", 12, dark)
text(PX + PW / 2, PY + PH - 16, "invoice.pdf · page 1", 11, grey, 400, SANS, "middle")

# ---------------------------------------------------------------- arrows
arrow(f"M{AX + AW - 20} {AY + 185} L{OX - 4} {AY + 185}", LIME)                 # agent -> tools
arrow(f"M{OX + OW} {OY + 130} C{OX + OW + 30} {OY + 130} {PX - 50} {PY + 290} {PX - 6} {PY + 290}", MUTE)  # tools -> page
arrow(f"M{PX - 4} {PY + 312} C{PX - 30} {PY + 312} {OX + OW + 20} {OY + 310} {OX + OW - 12} {OY + 300}", RW)  # page -> verdict
arrow(f"M{OX + 16} {OY + 300} C{OX - 20} {OY + 300} {AX + AW + 10} {AY + 271} {AX + AW - 16} {AY + 271}", RW)  # verdict -> agent

add("</svg>")
dst = Path(__file__).resolve().parent.parent / "agent-loop.svg"
dst.write_text("\n".join(out) + "\n")
print("wrote", dst)
