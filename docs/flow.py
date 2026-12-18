"""Draw docs/flow-light.svg and docs/flow-dark.svg: one Claude Code session through this config.

Run: python3 docs/flow.py   (stdlib only; rewrites both files)

Pure vector, transparent background: the README's <picture> picks the light or dark file to
match GitHub's theme (light, dark or auto). Icons: Lucide (ISC), shapes copied into icons.json.
Motion: light flows along the line all the time; a tool call (glowing dot with a trail) passes
the guards to the stop checks; a blocked call turns off to "Blocked"; arrows circle the two loops
(next tool call, plan not done). Reduced motion stops all of it.
"""

from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).parent
ICONS = json.loads((HERE / "icons.json").read_text())["icons"]

W, H = 1200, 640
TR = 330  # y of the main line
P = 6.0  # seconds per tool-call cycle
SANS = "ui-sans-serif, -apple-system, 'Segoe UI', Roboto, 'Helvetica Neue', sans-serif"
MONO = "ui-monospace, 'SF Mono', Menlo, Consolas, monospace"

THEMES = {
    "light": dict(ink="#0b1220", muted="#596273", faint="#c9cfd8",
                  sky="#2563eb", teal="#0d9488", violet="#7c3aed", amber="#d97706", rose="#e11d48"),
    "dark": dict(ink="#f1f5f9", muted="#94a0b2", faint="#2b3340",
                 sky="#60a5fa", teal="#2dd4bf", violet="#a78bfa", amber="#fbbf24", rose="#fb7185"),
}

# stage: x, node radius, colour key, icon, title, event, rows (icon, hook), note lines
STAGES = [
    dict(x=120, r=34, c="sky", icon="message-square-text", title="You type", event="UserPromptSubmit",
         rows=[("list-checks", "config-inventory")], note=["Talk config: Claude", "sees what's there."]),
    dict(x=382, r=42, c="teal", icon="shield-check", title="Before each tool call", event="PreToolUse",
         rows=[("server-off", "block-prod"), ("key-round", "block-secrets"), ("folder-x", "rm-root-guard"),
               ("git-commit-horizontal", "git-identity-guard"), ("wallet", "spend-guard")], note=[]),
    dict(x=600, r=34, c="violet", icon="square-terminal", title="The tool runs", event="any tool",
         rows=[], note=["Bash, Read, Edit,", "Chrome and more"]),
    dict(x=792, r=34, c="sky", icon="wand-sparkles", title="After an edit", event="PostToolUse",
         rows=[("wand-sparkles", "format-on-edit")], note=["Formats the file", "Claude just wrote."]),
    dict(x=1024, r=38, c="amber", icon="octagon-pause", title="Before Claude stops", event="Stop",
         rows=[("database", "prod-data-guard"), ("list-todo", "plan-gate")],
         note=["Prod data stays in prod.", "Open plan lines get built."]),
]


def esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def text(x, y, s, size, fill, weight=400, family=SANS, anchor="middle", cls="", extra="") -> str:
    c = f' class="{cls}"' if cls else ""
    return (f'<text{c} x="{x:.1f}" y="{y:.1f}" font-family="{family}" font-size="{size}" font-weight="{weight}" '
            f'fill="{fill}" text-anchor="{anchor}" {extra}>{esc(s)}</text>')


def icon(name: str, x: float, y: float, size: float, color: str, width: float = 2.0) -> str:
    """A Lucide icon centred on (x, y)."""
    parts = "".join(f"<{tag} " + " ".join(f'{k}="{v}"' for k, v in a.items()) + "/>" for tag, a in ICONS[name])
    return (f'<g transform="translate({x - size / 2:.1f},{y - size / 2:.1f}) scale({size / 24:.4f})" fill="none" '
            f'stroke="{color}" stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round">{parts}</g>')


def motion(path: str, period: float, frac: float, begin: float) -> str:
    return (f'<animateMotion dur="{period}s" begin="{begin:.3f}s" repeatCount="indefinite" calcMode="linear" '
            f'keyPoints="0;1;1" keyTimes="0;{frac:.4f};1" path="{path}"/>')


def fade(period: float, frac: float, begin: float, peak: float) -> str:
    return (f'<animate attributeName="opacity" dur="{period}s" begin="{begin:.3f}s" repeatCount="indefinite" '
            f'values="0;{peak};{peak};0;0" keyTimes="0;0.02;{frac - 0.02:.4f};{frac:.4f};1"/>')


def comet(path: str, color: str, period: float, travel: float, begin: float, r: float = 6) -> str:
    """A glowing dot with a fading trail that runs `path` in `travel` s, once every `period` s."""
    f = travel / period
    out = [f'<circle r="{r * 2.6:.1f}" fill="{color}" opacity="0" filter="url(#blur)">'
           f'{motion(path, period, f, begin)}{fade(period, f, begin, 0.45)}</circle>']
    for i, (rr, op) in enumerate([(r * 0.45, 0.25), (r * 0.6, 0.4), (r * 0.8, 0.6), (r, 1.0)]):
        b = begin - (3 - i) * 0.045  # trail circles run a little behind the head
        out.append(f'<circle r="{rr:.1f}" fill="{color}" opacity="0">{motion(path, period, f, b)}{fade(period, f, b, op)}</circle>')
    return f'<g class="move">{"".join(out)}</g>'


def chevrons(path: str, color: str, dur: float, n: int = 3) -> str:
    """Small arrows that keep circling a loop, pointing the way they go."""
    return '<g class="move">' + "".join(
        f'<path d="M-5,-5 L2,0 L-5,5" fill="none" stroke="{color}" stroke-width="2.4" stroke-linecap="round" '
        f'stroke-linejoin="round"><animateMotion dur="{dur}s" begin="{-i * dur / n:.2f}s" repeatCount="indefinite" '
        f'rotate="auto" path="{path}"/></path>' for i in range(n)) + "</g>"


def ring(x: float, y: float, r: float, color: str, dur: float, begin: float, grow: float = 16) -> str:
    """A ring that keeps swelling out of a node and fading."""
    return (f'<circle class="move" cx="{x}" cy="{y}" r="{r}" fill="none" stroke="{color}" stroke-width="2" opacity="0">'
            f'<animate attributeName="r" values="{r};{r + grow}" dur="{dur}s" begin="{begin:.2f}s" repeatCount="indefinite"/>'
            f'<animate attributeName="opacity" values=".55;0" dur="{dur}s" begin="{begin:.2f}s" repeatCount="indefinite"/></circle>')


def draw(c: dict) -> str:
    css, defs, back, mid, front = [], [], [], [], []
    xs = [s["x"] for s in STAGES]
    g = STAGES[1]

    # --- defs: blur for halos, gradients for the title, the flowing line and the nodes
    defs.append('<filter id="blur" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="5"/></filter>')
    defs.append(f'<linearGradient id="title" x1="0" x2="1"><stop offset="0" stop-color="{c["teal"]}"/>'
                f'<stop offset="1" stop-color="{c["violet"]}"/></linearGradient>')
    defs.append(f'<linearGradient id="flow" gradientUnits="userSpaceOnUse" x1="{xs[0]}" x2="{xs[-1]}" y1="0" y2="0">'
                f'<stop offset="0" stop-color="{c["sky"]}"/><stop offset=".35" stop-color="{c["teal"]}"/>'
                f'<stop offset=".65" stop-color="{c["violet"]}"/><stop offset="1" stop-color="{c["amber"]}"/></linearGradient>')
    for s in STAGES:
        col = c[s["c"]]
        defs.append(f'<radialGradient id="n{s["x"]}"><stop offset="0" stop-color="{col}" stop-opacity=".30"/>'
                    f'<stop offset="1" stop-color="{col}" stop-opacity=".07"/></radialGradient>')

    # --- header
    front.append(text(40, 52, "One Claude Code session, through this config", 31, "url(#title)", 750, anchor="start"))
    front.append(text(40, 84, "Every tool call meets the guards first. A hit blocks it and tells Claude why, and the fix.",
                      17, c["muted"], anchor="start"))
    front.append(text(40, 126, "LOADED EVERY SESSION", 12.5, c["muted"], 650, anchor="start", extra='letter-spacing="1.6"'))
    x = 40
    for ic, label in [("scroll-text", "CLAUDE.md rules"), ("scissors", "terse output style"),
                      ("gauge", "status line"), ("graduation-cap", "lessons, read when needed")]:
        front.append(icon(ic, x + 10, 152, 20, c["violet"]))
        front.append(text(x + 28, 158, label, 16, c["ink"], 500, anchor="start"))
        x += 28 + len(label) * 7.6 + 34

    # --- the main line: a quiet base plus light that keeps flowing along it
    for a, b in zip(STAGES, STAGES[1:]):
        x1, x2 = a["x"] + a["r"] + 6, b["x"] - b["r"] - 6
        back.append(f'<line x1="{x1}" y1="{TR}" x2="{x2}" y2="{TR}" stroke="{c["faint"]}" stroke-width="2"/>')
        back.append(f'<line class="flow" x1="{x1}" y1="{TR}" x2="{x2}" y2="{TR}" stroke="url(#flow)" '
                    f'stroke-width="3.2" stroke-linecap="round" stroke-dasharray="1 15"/>')
    css.append("@keyframes flow { to { stroke-dashoffset: -32 } }\n.flow { animation: flow 0.9s linear infinite }\n")

    # --- loops above the line
    s3, s4 = STAGES[3], STAGES[4]
    outer = f"M{s4['x']},{TR - s4['r'] - 4} C{s4['x']},128 {g['x'] + 22},128 {g['x'] + 22},{TR - g['r'] - 2}"
    inner = f"M{s3['x']},{TR - s3['r'] - 4} C{s3['x']},236 {g['x'] + 44},232 {g['x'] + 37},{TR - 20}"
    for path, col in [(outer, c["amber"]), (inner, c["teal"])]:
        back.append(f'<path d="{path}" fill="none" stroke="{col}" stroke-width="2" stroke-dasharray="4 7" opacity=".55"/>')
    mid.append(chevrons(outer, c["amber"], 4.2))
    mid.append(chevrons(inner, c["teal"], 3.0))
    front.append(icon("hammer", s4["x"] + 26, 226, 17, c["amber"]))
    front.append(text(s4["x"] + 40, 232, "plan not done:", 15.5, c["amber"], 650, anchor="start"))
    front.append(text(s4["x"] + 40, 252, "keep building", 15.5, c["amber"], 650, anchor="start"))
    front.append(icon("repeat", 560, 216, 17, c["teal"]))
    front.append(text(574, 222, "next tool call", 15.5, c["teal"], 650, anchor="start"))

    # --- the blocked turn-off, up and left of the guards
    bx, by = 120, 214
    ly = by + 40  # the turn-off runs under the label, then rises into the node
    off = f"C{g['x'] - 40},{ly} {g['x'] - 80},{ly} {g['x'] - 130},{ly} H{bx + 26} Q{bx + 14},{ly} {bx + 12},{by + 22}"
    back.append(f'<path d="M{g["x"] - 22},{TR - g["r"] + 6} {off}" fill="none" stroke="{c["rose"]}" '
                f'stroke-width="2" stroke-dasharray="4 7" opacity=".55"/>')
    back.append(f'<circle cx="{bx}" cy="{by}" r="24" fill="{c["rose"]}" fill-opacity=".12" stroke="{c["rose"]}" stroke-opacity=".6"/>')
    front.append(icon("shield-x", bx, by, 24, c["rose"]))
    front.append(text(bx + 36, by - 2, "Blocked", 17, c["rose"], 700, anchor="start"))
    front.append(text(bx + 36, by + 18, "Claude reads why, and the fix", 15, c["muted"], anchor="start"))

    # --- stages: node, title, event, hook rows, note
    for i, s in enumerate(STAGES):
        x, r, col = s["x"], s["r"], c[s["c"]]
        mid.append(f'<circle cx="{x}" cy="{TR}" r="{r}" fill="url(#n{x})" stroke="{col}" stroke-opacity=".7" stroke-width="1.6"/>')
        mid.append(ring(x, TR, r, col, 2.4, -i * 0.45))
        mid.append(icon(s["icon"], x, TR, r * 0.95, col, 1.9))
        front.append(text(x, TR + r + 38, s["title"], 19.5, c["ink"], 700))
        front.append(text(x, TR + r + 62, s["event"], 14, c["muted"], 500, MONO))
        y = TR + r + 100
        if s["rows"]:
            longest = max(len(h) for _, h in s["rows"])
            left = x - (26 + longest * 10.2) / 2
            for j, (ic, hook) in enumerate(s["rows"]):
                ry = y + j * 33
                name = f"scan{i}{j}"  # a bar beside each hook lights in turn: the guard checking it
                front.append(f'<rect class="{name}" x="{left - 12}" y="{ry - 15}" width="4" height="22" rx="2" fill="{col}"/>')
                front.append(icon(ic, left + 9, ry - 4, 18, col, 2.1))
                front.append(text(left + 26, ry + 2, hook, 17, c["ink"], 500, MONO, anchor="start"))
                css.append(f"@keyframes {name} {{ 0%, 100% {{ opacity: .15 }} 8% {{ opacity: 1 }} 30% {{ opacity: .15 }} }}\n"
                           f".{name} {{ animation: {name} 2.2s ease-in-out infinite; animation-delay: {j * 0.22 + i * 0.3:.2f}s }}\n")
            y += len(s["rows"]) * 33 + 8
        for k, line in enumerate(s["note"]):
            front.append(text(x, y + k * 23, line, 16, c["muted"]))
        if i == 4:
            ry = y + len(s["note"]) * 23 + 10
            front.append(icon("send", x - 62, ry - 5, 18, c["teal"], 2.1))
            front.append(text(x - 46, ry + 1, "then it replies", 16.5, c["teal"], 650, anchor="start"))

    # --- tool calls: one passes every check, one is blocked and turns off
    front.append(comet(f"M{xs[0] + 36},{TR} H{xs[4] - 40}", c["teal"], P, 3.4, 0.0))
    turn = f"M{xs[0] + 36},{TR} H{g['x'] - 32} Q{g['x'] - 22},{TR - 4} {g['x'] - 22},{TR - g['r'] + 6} {off}"
    front.append(comet(turn, c["rose"], P, 2.2, -3.0))
    # the Blocked node flares as the blocked call lands: 2.2 s into its run, which starts at 3.0 s of each cycle
    front.append(f'<circle class="move" cx="{bx}" cy="{by}" r="24" fill="none" stroke="{c["rose"]}" stroke-width="3" opacity="0">'
                 f'<animate attributeName="r" values="24;24;44;44" keyTimes="0;.0001;.25;1" dur="{P}s" begin="5.2s" repeatCount="indefinite"/>'
                 f'<animate attributeName="opacity" values="0;1;0;0" keyTimes="0;.0001;.25;1" dur="{P}s" begin="5.2s" repeatCount="indefinite"/></circle>')

    css.append("@media (prefers-reduced-motion: reduce) { .move { display: none } .flow, [class^=scan] { animation: none } }\n")
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" '
        f'aria-labelledby="t d"><title id="t">One Claude Code session, through this config</title>'
        f'<desc id="d">Your prompt, then for every tool call the PreToolUse guards (block-prod, block-secrets, '
        f'rm-root-guard, git-identity-guard, spend-guard), the tool, format-on-edit after an edit, and before '
        f'stopping prod-data-guard and plan-gate, then the reply. A guard hit blocks the call; plan-gate sends '
        f'Claude back to work while the plan has open lines.</desc>'
        f'<defs>{"".join(defs)}</defs><style>{"".join(css)}</style>'
        + "".join(back) + "".join(mid) + "".join(front) + "</svg>\n"
    )


if __name__ == "__main__":
    for name, colors in THEMES.items():
        (HERE / f"flow-{name}.svg").write_text(draw(colors))
        print(f"wrote docs/flow-{name}.svg")
