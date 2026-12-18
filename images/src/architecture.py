#!/usr/bin/env python3
"""Generate images/architecture.svg (run: python3 images/src/architecture.py).

Render to PNG with images/src/render.sh. Icons are Lucide-style line icons
drawn inline (24x24 grid, stroke 2), so the SVG has no external assets.
"""
from pathlib import Path

W, H = 1200, 760
FONT = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"
INK, MUTED = "#1b2733", "#5a6878"
C = {  # stroke, panel fill, icon tint
    "agent": ("#2f63c9", "#f2f6ff", "#e3ecff"),
    "harness": ("#0f7a5c", "#effaf5", "#daf3e8"),
    "model": ("#6b47c7", "#f6f2ff", "#ebe3ff"),
}

ICONS = {
    "user": '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
    "bot": '<rect x="4" y="8" width="16" height="12" rx="3"/><path d="M12 8V4"/><circle cx="12" cy="3" r="1"/>'
           '<path d="M9 13v2M15 13v2M2 14h2M20 14h2"/>',
    "book": '<path d="M2 4h6a4 4 0 0 1 4 4v13a3 3 0 0 0-3-3H2z"/><path d="M22 4h-6a4 4 0 0 0-4 4v13a3 3 0 0 1 3-3h7z"/>',
    "report": '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6"/>'
              '<path d="M8 13h8M8 17h5"/>',
    "plug": '<path d="M12 22v-5"/><path d="M9 8V2M15 8V2"/><path d="M18 8v4a6 6 0 0 1-12 0V8z"/>',
    "shield": '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><path d="m9 12 2 2 4-4"/>',
    "sliders": '<path d="M4 6h9M17 6h3M4 12h3M11 12h9M4 18h11M19 18h1"/><circle cx="15" cy="6" r="2"/>'
               '<circle cx="9" cy="12" r="2"/><circle cx="17" cy="18" r="2"/>',
    "gauge": '<path d="m12 14 4-4"/><path d="M3.34 19a10 10 0 1 1 17.32 0"/>',
    "folder": '<path d="M20 20a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.9a2 2 0 0 1-1.69-.9L9.6 3.9A2 2 0 0 0 7.93 3H4'
              'a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2Z"/>',
    "server": '<rect x="2" y="3" width="20" height="8" rx="2"/><rect x="2" y="13" width="20" height="8" rx="2"/>'
              '<path d="M6 7h.01M6 17h.01"/>',
    "cloud": '<path d="M17.5 19H9a7 7 0 1 1 6.71-9h1.79a4.5 4.5 0 1 1 0 9Z"/>',
    "lock": '<rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>',
    "layers": '<path d="m12 2 10 5-10 5L2 7z"/><path d="m2 17 10 5 10-5M2 12l10 5 10-5"/>',
    "check": '<circle cx="12" cy="12" r="10"/><path d="m8 12 3 3 5-6"/>',
    "clock": '<circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/>',
    "list": '<path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01"/>',
}

out = []
add = out.append


def icon(name, x, y, size, color, sw=2):
    s = size / 24
    add(f'<g transform="translate({x},{y}) scale({s})" fill="none" stroke="{color}" stroke-width="{sw / s * s:.2f}" '
        f'stroke-linecap="round" stroke-linejoin="round">{ICONS[name]}</g>')


def text(x, y, s, size=14, weight=400, color=INK, anchor="start", extra=""):
    s = s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    add(f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" fill="{color}" '
        f'text-anchor="{anchor}" {extra}>{s}</text>')


def panel(key, x, y, w, h, title, ico, note=None):
    stroke, fill, _ = C[key]
    add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="18" fill="{fill}" stroke="{stroke}" stroke-opacity=".25"/>')
    icon(ico, x + 20, y + 18, 22, stroke)
    text(x + 52, y + 36, title, 19, 700, stroke)
    if note:
        text(x + 20, y + 62, note, 13, 400, MUTED)


def card(key, x, y, w, h, ico, title, sub=None, solid=False):
    stroke, _, tint = C[key]
    fill = stroke if solid else "#ffffff"
    add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="12" fill="{fill}" stroke="{stroke}" '
        f'stroke-width="1.5" filter="url(#sh)"/>')
    cy = y + h / 2
    add(f'<circle cx="{x + 30}" cy="{cy}" r="17" fill="{"#ffffff33" if solid else tint}"/>')
    icon(ico, x + 19, cy - 11, 22, "#ffffff" if solid else stroke)
    tc, sc = ("#ffffff", "#e8eefc") if solid else (INK, MUTED)
    if sub:
        text(x + 58, cy - 3, title, 16, 700, tc)
        text(x + 58, cy + 16, sub, 12.5, 400, sc)
    else:
        text(x + 58, cy + 6, title, 16, 700, tc)


def arrow(d, color, label=None, lx=None, ly=None, both=False, dash=False):
    m = f'marker-end="url(#a-{color[1:]})"' + (f' marker-start="url(#s-{color[1:]})"' if both else "")
    da = ' stroke-dasharray="5 4"' if dash else ""
    add(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="2"{da} {m}/>')
    if label:
        w = 7.1 * len(label) + 14
        add(f'<rect x="{lx - w / 2}" y="{ly - 11}" width="{w}" height="22" rx="11" fill="#ffffff" stroke="{color}" '
            f'stroke-opacity=".35"/>')
        text(lx, ly + 4.5, label, 12, 600, color, "middle")


def chip(x, y, w, label, color):
    add(f'<rect x="{x}" y="{y}" width="{w}" height="30" rx="15" fill="#ffffff" stroke="{color}" stroke-opacity=".5"/>')
    text(x + w / 2, y + 20, label, 13, 600, color, "middle")


# ---------- canvas ----------
add(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" '
    f'font-family="{FONT}">')
defs = ['<filter id="sh" x="-10%" y="-20%" width="120%" height="150%">'
        '<feDropShadow dx="0" dy="2" stdDeviation="2.5" flood-color="#0b1f33" flood-opacity=".10"/></filter>']
for col in {v[0] for v in C.values()} | {INK}:
    k = col[1:]
    defs.append(f'<marker id="a-{k}" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="7" markerHeight="7" '
                f'orient="auto"><path d="M0 0L10 5L0 10z" fill="{col}"/></marker>')
    defs.append(f'<marker id="s-{k}" viewBox="0 0 10 10" refX="1.5" refY="5" markerWidth="7" markerHeight="7" '
                f'orient="auto"><path d="M10 0L0 5L10 10z" fill="{col}"/></marker>')
add("<defs>" + "".join(defs) + "</defs>")
add(f'<rect width="{W}" height="{H}" rx="16" fill="#ffffff"/>')

# title
text(W / 2, 50, "aiperf-harness", 30, 800, INK, "middle", 'letter-spacing="-0.5"')
text(W / 2, 76, "Ask your coding agent to benchmark LLM endpoints. Get a report you can check.", 15, 400, MUTED,
     "middle")

ag, hs, md = C["agent"][0], C["harness"][0], C["model"][0]

# ---------- column A: agent ----------
panel("agent", 24, 100, 320, 600, "Coding agent", "bot", "Claude Code (tested) or any MCP agent")
card("agent", 48, 180, 272, 60, "user", "You", "chat · /sweep · sweep.sh")
card("agent", 48, 270, 272, 60, "bot", "Coding agent", "decides what to run")
# skill chip attached to agent
add(f'<rect x="72" y="342" width="224" height="40" rx="10" fill="#ffffff" stroke="{ag}" stroke-opacity=".45" '
    f'stroke-dasharray="4 3"/>')
icon("book", 84, 351, 20, ag)
text(112, 360, "Benchmarking skill", 13, 700, INK)
text(112, 375, "SKILL.md · AGENTS.md", 11.5, 400, MUTED)
card("agent", 48, 600, 272, 60, "report", "Markdown report", "summary · results · evidence", solid=True)

arrow("M184 240 V266", ag, "prompt", 184, 253)
arrow("M184 382 V596", ag, "writes report", 184, 490)

# ---------- column B: harness ----------
panel("harness", 392, 100, 464, 600, "aiperf-harness", "layers", "Runs only what harness.yaml allows · one run at a time")
# safety boundary
add(f'<rect x="410" y="244" width="436" height="214" rx="14" fill="#ffffff" fill-opacity=".55" stroke="{hs}" '
    f'stroke-width="1.6" stroke-dasharray="7 5"/>')
add(f'<rect x="428" y="232" width="150" height="24" rx="12" fill="{hs}"/>')
icon("lock", 438, 237, 14, "#ffffff")
text(458, 249, "Safety boundary", 12.5, 700, "#ffffff")

card("harness", 436, 270, 200, 60, "plug", "MCP server", "MCPShell · 6 tools")
card("harness", 436, 380, 200, 60, "shield", "Validate & run", "check · lock · time limit")
card("harness", 660, 380, 176, 60, "sliders", "harness.yaml", "what may run")
card("harness", 436, 490, 200, 60, "gauge", "AIPerf", "load generator")
card("harness", 436, 600, 200, 60, "folder", "Run artifacts", "raw results · run.json")

arrow("M536 330 V376", hs)
arrow("M660 410 H640", hs, None)
arrow("M536 440 V486", hs, "runs", 575, 463)
arrow("M536 550 V596", hs, "writes", 581, 573)
# summary rail (left side): artifacts -> MCP
arrow("M436 630 H420 V352 H476 V334", hs, None)
add(f'<rect x="400" y="466" width="40" height="96" rx="11" fill="#ffffff" stroke="{hs}" stroke-opacity=".35"/>')
text(420, 514, "summary · jq", 12, 600, hs, "middle", 'transform="rotate(-90 420 514)"')

# agent <-> MCP
arrow("M320 300 H432", INK, "MCP", 376, 300, both=True)

# ---------- column C: model server ----------
panel("model", 904, 100, 272, 600, "Model server", "server", "One endpoint · local or remote")
chip(928, 180, 104, "Ollama", md)
chip(1048, 180, 104, "vLLM", md)
chip(928, 226, 104, "NVIDIA NIM", md)
chip(1048, 226, 104, "SGLang", md)
chip(928, 272, 224, "Hosted API", md)
add(f'<path d="M1040 302 V330" stroke="{md}" stroke-width="2" fill="none" stroke-dasharray="3 3"/>')
add(f'<rect x="928" y="330" width="224" height="58" rx="12" fill="{C["model"][2]}" stroke="{md}" stroke-opacity=".35"/>')
text(1040, 355, "any OpenAI-compatible", 13, 700, md, "middle")
text(1040, 374, "server works", 13, 400, md, "middle")
arrow("M1040 388 V486", md)
card("model", 928, 490, 224, 60, "cloud", "/v1 API", "chat · completions")

arrow("M636 520 H924", INK, "HTTP load test", 780, 520, both=True)

# ---------- footer ----------
fy = 728
items = [("check", "Only configured values run"), ("clock", "Bounded, one run at a time"),
         ("folder", "Every run kept as evidence"), ("list", "Numbers come from get_summary")]
x = 60
for ico, label in items:
    icon(ico, x, fy - 15, 18, MUTED)
    text(x + 26, fy, label, 13, 500, MUTED)
    x += 280

add("</svg>")
Path(__file__).resolve().parent.parent.joinpath("architecture.svg").write_text("\n".join(out))
print("wrote images/architecture.svg")
