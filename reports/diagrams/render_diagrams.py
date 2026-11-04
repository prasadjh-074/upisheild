"""Render simple dependency-free SVG diagrams from the checked-in architecture."""

from pathlib import Path


OUT = Path(__file__).parent


def esc(value: str) -> str:
    return value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def box(x, y, w, h, title, subtitle="", fill="#eef4ff", stroke="#3568a8"):
    lines = [f'<text x="{x + 12}" y="{y + 24}" class="title">{esc(title)}</text>']
    if subtitle:
        for i, line in enumerate(subtitle.splitlines()):
            lines.append(f'<text x="{x + 12}" y="{y + 44 + i * 16}" class="sub">{esc(line)}</text>')
    return [f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="12" fill="{fill}" stroke="{stroke}" stroke-width="2"/>', *lines]


def arrow(x1, y1, x2, y2, label=""):
    parts = [f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="#667085" stroke-width="2" marker-end="url(#arrow)"/>']
    if label:
        parts.append(f'<text x="{(x1+x2)//2}" y="{(y1+y2)//2-6}" class="label">{esc(label)}</text>')
    return parts


def svg(width, height, title, body):
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">
<defs><marker id="arrow" markerWidth="10" markerHeight="10" refX="8" refY="3" orient="auto"><path d="M0,0 L0,6 L9,3 z" fill="#667085"/></marker></defs>
<style>.title{{font:600 16px -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;fill:#14213d}}.sub{{font:13px -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;fill:#475467}}.label{{font:12px -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;fill:#667085}}.heading{{font:700 24px -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;fill:#14213d}}.note{{font:13px -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;fill:#475467}}</style>
<rect width="100%" height="100%" fill="#fbfcfe"/>
<text x="32" y="38" class="heading">{esc(title)}</text>
{''.join(body)}
</svg>'''


def architecture():
    b = []
    b += box(30, 90, 170, 72, "Ordered CSV", "event_time/\nordered_transactions.csv")
    b += box(250, 90, 170, 72, "Replayer", "cmd/replayer")
    b += box(470, 90, 190, 72, "Detector engine", "24h graph + bounded rules")
    b += box(710, 90, 180, 72, "Rule candidates", "manual_review_only", fill="#eaf7ee", stroke="#2f855a")
    b += box(940, 90, 150, 72, "Store", "Redis / memory")
    b += box(1140, 40, 170, 62, "Redis", "TTL + latest account", fill="#fff3df", stroke="#b7791f")
    b += box(1140, 140, 170, 62, "Memory", "bounded fallback", fill="#fff3df", stroke="#b7791f")
    b += box(940, 250, 150, 72, "API", "/health · /risk · /events")
    b += box(1140, 250, 170, 72, "Dashboard", "embedded local review UI")
    b += box(470, 250, 190, 72, "M6 simulator", "streaming / daily / weekly")
    b += box(250, 250, 170, 72, "Reports", "CSV, JSON, charts")
    b += arrow(200, 126, 250, 126)
    b += arrow(420, 126, 470, 126)
    b += arrow(660, 126, 710, 126)
    b += arrow(890, 126, 940, 126)
    b += arrow(1015, 162, 1015, 250)
    b += arrow(1090, 126, 1140, 72, "configured")
    b += arrow(1090, 145, 1140, 171, "fallback")
    b += arrow(1090, 286, 1140, 286)
    b += arrow(500, 162, 500, 250)
    b += arrow(470, 286, 420, 286)
    return svg(1340, 370, "UPIShield system architecture", b)


def sequence():
    b = []
    cols = [(110, "Replayer"), (350, "Detector"), (590, "Store"), (830, "Redis"), (1070, "API / SSE")]
    for x, label in cols:
        b += [f'<line x1="{x}" y1="90" x2="{x}" y2="530" stroke="#98a2b3" stroke-dasharray="6 6"/>', f'<text x="{x-42}" y="70" class="title">{label}</text>']
    events = [(130, 110, 350, "timestamp group"), (175, 350, 590, "Put(candidate)"), (220, 590, 830, "SET + EX ttl"), (265, 830, 590, "stored / refreshed"), (320, 590, 1070, "risk lookup"), (365, 1070, 590, "latest candidate"), (410, 590, 1070, "publish flag"), (455, 1070, 590, "SSE event")]
    for y, x1, x2, label in events:
        b += [f'<line x1="{x1}" y1="{y}" x2="{x2}" y2="{y}" stroke="#3568a8" stroke-width="2" marker-end="url(#arrow)"/>', f'<text x="{(x1+x2)//2-48}" y="{y-8}" class="label">{esc(label)}</text>']
    b += [f'<text x="820" y="505" class="note">If Redis fails, the store mirrors into bounded memory and continues serving.</text>']
    return svg(1340, 570, "UML sequence: candidate storage and lookup", b)


(OUT / "system_architecture.svg").write_text(architecture(), encoding="utf-8")
(OUT / "uml_sequence.svg").write_text(sequence(), encoding="utf-8")
