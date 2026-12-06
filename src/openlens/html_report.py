"""Self-contained HTML report: model text on the left, page with boxes on the right."""

from __future__ import annotations

from typing import TYPE_CHECKING

from .types import FAITHFUL, Label

if TYPE_CHECKING:  # pragma: no cover
    from .report import Report

_CSS = """
:root{--ink:#0E1116;--mute:#5B6472;--line:#E6E8EC;--bg:#FAFAF9;--card:#fff;
--ok:#16A34A;--norm:#65A30D;--rw:#F59E0B;--un:#E11D48;--om:#6366F1}
*{box-sizing:border-box}body{margin:0;font:14px/1.55 ui-sans-serif,system-ui,-apple-system,"Segoe UI",Inter,sans-serif;color:var(--ink);background:var(--bg)}
header{display:flex;gap:28px;align-items:center;padding:18px 28px;border-bottom:1px solid var(--line);background:var(--card);position:sticky;top:0;z-index:5}
.brand{font-weight:700;letter-spacing:-.02em;font-size:16px;display:flex;gap:8px;align-items:center}
.metric b{font-size:22px;letter-spacing:-.02em;font-variant-numeric:tabular-nums}.metric span{display:block;color:var(--mute);font-size:11px;text-transform:uppercase;letter-spacing:.06em}
.chips{display:flex;gap:6px;flex-wrap:wrap;margin-left:auto}.chip{border:1px solid var(--line);border-radius:999px;padding:3px 10px;font-size:12px;cursor:pointer;user-select:none;background:var(--card)}
.chip i{display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:6px;vertical-align:0}.chip.off{opacity:.35}
main{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:0;min-height:calc(100vh - 70px)}
.text{padding:24px 28px;white-space:pre-wrap;font:13.5px/1.75 ui-monospace,SFMono-Regular,Menlo,monospace;border-right:1px solid var(--line);background:var(--card)}
.pages{padding:24px;overflow:auto}.page{position:relative;margin:0 auto 24px;box-shadow:0 1px 3px rgba(0,0,0,.08);background:#fff}
.page img{display:block;width:100%;height:auto}.page svg{position:absolute;inset:0;width:100%;height:100%}
.s{border-radius:3px;padding:0 1px;cursor:default}.s.rewritten{background:#FEF3C7;box-shadow:inset 0 -2px var(--rw)}
.s.unsupported{background:#FFE4E6;box-shadow:inset 0 -2px var(--un)}.s.normalized{box-shadow:inset 0 -1px #BEF264}
.s.crit.rewritten,.s.crit.unsupported{font-weight:700}.om{color:var(--om);background:#EEF2FF;border-radius:3px;padding:0 3px;text-decoration:line-through;text-decoration-color:#A5B4FC}
.s.hot,.om.hot{outline:2px solid var(--ink)}rect.hot{stroke:var(--ink)!important;stroke-width:4!important}
body.hide-confirmed .s.confirmed,body.hide-normalized .s.normalized{background:none;box-shadow:none}
body.hide-rewritten .s.rewritten,body.hide-unsupported .s.unsupported{background:none;box-shadow:none}body.hide-omitted .om{display:none}
body.hide-confirmed rect.confirmed,body.hide-normalized rect.normalized,body.hide-rewritten rect.rewritten,body.hide-unsupported rect.unsupported,body.hide-omitted rect.omitted{display:none}
#tip{position:fixed;pointer-events:none;background:var(--ink);color:#fff;font-size:12px;padding:6px 9px;border-radius:6px;max-width:360px;display:none;z-index:9}
@media (max-width:900px){main{grid-template-columns:1fr}.text{border-right:0}}
"""

_JS = """
const tip=document.getElementById('tip');
function link(id,on){document.querySelectorAll('[data-i="'+id+'"]').forEach(e=>e.classList.toggle('hot',on));}
document.querySelectorAll('[data-i]').forEach(e=>{
 e.addEventListener('mouseenter',ev=>{link(e.dataset.i,true);if(e.dataset.t){tip.textContent=e.dataset.t;tip.style.display='block';}});
 e.addEventListener('mousemove',ev=>{tip.style.left=(ev.clientX+14)+'px';tip.style.top=(ev.clientY+14)+'px';});
 e.addEventListener('mouseleave',()=>{link(e.dataset.i,false);tip.style.display='none';});
 e.addEventListener('click',()=>{const t=[...document.querySelectorAll('[data-i="'+e.dataset.i+'"]')].find(x=>x!==e);if(t)t.scrollIntoView({behavior:'smooth',block:'center'});});
});
document.querySelectorAll('.chip').forEach(c=>c.addEventListener('click',()=>{c.classList.toggle('off');document.body.classList.toggle('hide-'+c.dataset.l);}));
"""

_MARK = (
    '<svg width="26" height="18" viewBox="0 0 120 80" aria-hidden="true">'
    '<circle cx="45" cy="40" r="30" fill="none" stroke="currentColor" stroke-width="9"/>'
    '<circle cx="75" cy="40" r="30" fill="none" stroke="currentColor" stroke-width="9"/>'
    '<path d="M60 14.02A30 30 0 0 1 60 65.98A30 30 0 0 1 60 14.02Z" fill="#C8F560"/></svg>'
)


def _tip(s) -> str:
    parts = [s.label.value + (" · critical" if s.critical else "")]
    if s.evidence and s.label is not Label.OMITTED:
        parts.append(f"page: {s.evidence}")
    if s.reason:
        parts.append(s.reason.replace("_", " "))
    if s.support is not None:
        parts.append(f"witness support {s.support:.0%}")
    if s.label not in FAITHFUL and s.label is not Label.OMITTED:
        parts.append(f"reader conf {s.reader_conf:.0%}")
    return " | ".join(parts)


def render(report: "Report", max_image_width: int = 1400) -> str:
    from .report import COLORS, esc, image_data_uri

    text = report.text
    ids = {id(s): i for i, s in enumerate(report.spans)}

    # Omitted spans are shown inline, after the closest preceding output span on the same page.
    out_spans = sorted((s for s in report.output_spans), key=lambda s: s.start)
    omitted_after = {}
    for s in report.omitted:
        omitted_after.setdefault(_anchor_offset(s, report), []).append(s)

    chunks, pos = [], 0
    for s in out_spans:
        chunks.append(esc(text[pos : s.start]))
        for o in omitted_after.pop(pos, []) if pos else []:
            chunks.append(f'<span class="om" data-i="{ids[id(o)]}" data-t="{esc(_tip(o))}">{esc(o.text)}</span> ')
        cls = f"s {s.label.value}" + (" crit" if s.critical else "")
        chunks.append(f'<span class="{cls}" data-i="{ids[id(s)]}" data-t="{esc(_tip(s))}">{esc(text[s.start:s.end])}</span>')
        pos = s.end
    chunks.append(esc(text[pos:]))
    for group in omitted_after.values():
        for o in group:
            chunks.append(f' <span class="om" data-i="{ids[id(o)]}" data-t="{esc(_tip(o))}">{esc(o.text)}</span>')

    pages_html = []
    for p in report.pages:
        if p.image is None:
            continue
        rects = []
        for s in report.spans:
            if s.page != p.index or s.bbox is None:
                continue
            x0, y0, x1, y1 = s.bbox
            col = COLORS[s.label]
            op = "0.12" if s.label in FAITHFUL else "0.28"
            rects.append(
                f'<rect class="{s.label.value}" data-i="{ids[id(s)]}" data-t="{esc(_tip(s))}" x="{x0-1:.1f}" y="{y0-1:.1f}" '
                f'width="{x1-x0+2:.1f}" height="{y1-y0+2:.1f}" rx="3" fill="{col}" fill-opacity="{op}" stroke="{col}" stroke-width="2"/>'
            )
        pages_html.append(
            f'<div class="page"><img src="{image_data_uri(p.image, max_image_width)}" alt="page {p.index + 1}">'
            f'<svg viewBox="0 0 {p.width} {p.height}" preserveAspectRatio="none">{"".join(rects)}</svg></div>'
        )

    c = report.counts
    chips = "".join(
        f'<span class="chip" data-l="{lab.value}"><i style="background:{COLORS[lab]}"></i>{lab.value} {c[lab.value]}</span>'
        for lab in Label
    )
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>openlens report</title><style>{_CSS}</style></head>
<body><header><div class="brand">{_MARK}openlens</div>
<div class="metric"><b>{report.score:.1%}</b><span>faithfulness</span></div>
<div class="metric"><b>{report.coverage:.1%}</b><span>coverage</span></div>
<div class="metric"><b>{len(report.issues)}</b><span>issues</span></div>
<div class="chips">{chips}</div></header>
<main><div class="text">{"".join(chunks)}</div><div class="pages">{"".join(pages_html)}</div></main>
<div id="tip"></div><script>{_JS}</script></body></html>"""


def _anchor_offset(o, report) -> int:
    """Character offset in the model text after which an omitted span should be shown."""
    best = 0
    for s in report.output_spans:
        if s.page == o.page and s.bbox and o.bbox and (s.bbox[1], s.bbox[0]) <= (o.bbox[1], o.bbox[0]):
            best = max(best, s.end)
    return best
