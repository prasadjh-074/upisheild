"""Generate evidence charts from existing project JSON outputs only."""

from pathlib import Path
import json
import math

from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "reports" / "charts"


def read_json(path):
    with path.open() as handle:
        return json.load(handle)


def font(size, bold=False):
    candidates = [
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf" if bold else "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/System/Library/Fonts/SFNS.ttf",
    ]
    for candidate in candidates:
        if Path(candidate).exists():
            return ImageFont.truetype(candidate, size)
    return ImageFont.load_default()


PALETTE = ["#1b4965", "#5fa8d3", "#ca6702", "#2a9d8f", "#6d597a", "#bb3e03"]
TEXT = "#102a43"
MUTED = "#52606d"
GRID = "#d9e2ec"
BG = "#f7fafc"


def esc(value):
    return str(value).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def write_svg_bar(path, title, subtitle, categories, series, y_label, fmt, max_value=None):
    width, height = 1120, 650
    left, top, right, bottom = 125, 110, 35, 105
    plot_w, plot_h = width - left - right, height - top - bottom
    values = [v for _, vals in series for v in vals]
    upper = max_value or max(values or [1])
    upper *= 1.14
    n = len(categories)
    group_w = plot_w / max(n, 1)
    bar_w = min(92, group_w / (len(series) + 1.5))
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">', f'<rect width="100%" height="100%" fill="{BG}"/>', f'<text x="{left}" y="45" font-family="Arial" font-size="28" font-weight="700" fill="{TEXT}">{esc(title)}</text>', f'<text x="{left}" y="75" font-family="Arial" font-size="15" fill="{MUTED}">{esc(subtitle)}</text>']
    for tick in range(6):
        value = upper * tick / 5
        y = top + plot_h - plot_h * tick / 5
        parts.append(f'<line x1="{left}" y1="{y:.1f}" x2="{width-right}" y2="{y:.1f}" stroke="{GRID}"/>')
        parts.append(f'<text x="{left-12}" y="{y+5:.1f}" text-anchor="end" font-family="Arial" font-size="13" fill="{MUTED}">{esc(fmt(value))}</text>')
    for i, category in enumerate(categories):
        center = left + group_w * (i + 0.5)
        total_w = len(series) * bar_w
        start = center - total_w / 2
        for j, (name, vals) in enumerate(series):
            value = vals[i]
            bar_h = plot_h * value / upper if upper else 0
            x = start + j * bar_w
            y = top + plot_h - bar_h
            parts.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{bar_w-8:.1f}" height="{bar_h:.1f}" fill="{PALETTE[j % len(PALETTE)]}" rx="3"/>')
            parts.append(f'<text x="{x + (bar_w-8)/2:.1f}" y="{max(y-8, top+12):.1f}" text-anchor="middle" font-family="Arial" font-size="12" fill="{TEXT}">{esc(fmt(value))}</text>')
        parts.append(f'<text x="{center:.1f}" y="{top+plot_h+28}" text-anchor="middle" font-family="Arial" font-size="14" fill="{TEXT}">{esc(category)}</text>')
    parts.append(f'<text x="24" y="{top+plot_h/2:.1f}" transform="rotate(-90 24 {top+plot_h/2:.1f})" text-anchor="middle" font-family="Arial" font-size="14" fill="{MUTED}">{esc(y_label)}</text>')
    legend_x = left
    for j, (name, _) in enumerate(series):
        x = legend_x + j * 190
        parts.append(f'<rect x="{x}" y="{height-55}" width="14" height="14" fill="{PALETTE[j % len(PALETTE)]}" rx="2"/>')
        parts.append(f'<text x="{x+22}" y="{height-43}" font-family="Arial" font-size="14" fill="{TEXT}">{esc(name)}</text>')
    parts.append("</svg>")
    path.write_text("\n".join(parts))


def svg_to_png(svg_path, png_path, title, subtitle, categories, series, y_label, fmt, max_value=None):
    # Keep PNGs dependency-light and visually aligned with the SVG source.
    width, height = 1120, 650
    image = Image.new("RGB", (width, height), BG)
    draw = ImageDraw.Draw(image)
    title_font, subtitle_font, label_font, small_font = font(28, True), font(15), font(14), font(12)
    draw.text((125, 28), title, font=title_font, fill=TEXT)
    draw.text((125, 60), subtitle, font=subtitle_font, fill=MUTED)
    left, top, right, bottom = 125, 110, 35, 105
    plot_w, plot_h = width - left - right, height - top - bottom
    values = [v for _, vals in series for v in vals]
    upper = (max_value or max(values or [1])) * 1.14
    for tick in range(6):
        value = upper * tick / 5
        y = top + plot_h - plot_h * tick / 5
        draw.line((left, y, width-right, y), fill=GRID, width=1)
        text = fmt(value)
        tw = draw.textlength(text, font=small_font)
        draw.text((left-12-tw, y-7), text, font=small_font, fill=MUTED)
    group_w = plot_w / len(categories)
    bar_w = min(92, group_w / (len(series)+1.5))
    for i, category in enumerate(categories):
        center = left + group_w * (i + .5)
        total_w = len(series) * bar_w
        start = center - total_w / 2
        for j, (_, vals) in enumerate(series):
            value = vals[i]
            bar_h = plot_h * value / upper if upper else 0
            x = start + j * bar_w
            y = top + plot_h - bar_h
            draw.rounded_rectangle((x, y, x+bar_w-8, top+plot_h), radius=3, fill=PALETTE[j % len(PALETTE)])
            txt = fmt(value)
            tw = draw.textlength(txt, font=small_font)
            draw.text((x+(bar_w-8-tw)/2, max(y-16, top)), txt, font=small_font, fill=TEXT)
        tw = draw.textlength(category, font=label_font)
        draw.text((center-tw/2, top+plot_h+12), category, font=label_font, fill=TEXT)
    for j, (name, _) in enumerate(series):
        x = left + j * 190
        draw.rounded_rectangle((x, height-55, x+14, height-41), radius=2, fill=PALETTE[j % len(PALETTE)])
        draw.text((x+22, height-56), name, font=label_font, fill=TEXT)
    image.save(png_path)


def make_chart(stem, title, subtitle, categories, series, y_label, fmt, max_value=None):
    svg = OUT / f"{stem}.svg"
    png = OUT / f"{stem}.png"
    write_svg_bar(svg, title, subtitle, categories, series, y_label, fmt, max_value)
    svg_to_png(svg, png, title, subtitle, categories, series, y_label, fmt, max_value)


def main():
    m6 = read_json(ROOT / "event_time/m6_final_20261103/weekly_batch_metrics.json")
    modes = ["streaming", "daily_batch", "weekly_batch"]
    labels = ["Streaming", "Daily", "Weekly"]
    make_chart(
        "m6_time_to_flag",
        "M6 time to flag by availability mode",
        "Final-detector results; median and p90 from first labelled laundering timestamp",
        labels,
        [("Median seconds", [m6[m]["time_to_flag_median_seconds"] or 0 for m in modes]), ("P90 seconds", [m6[m]["time_to_flag_p90_seconds"] or 0 for m in modes])],
        "Seconds",
        lambda v: f"{v:,.0f}",
    )
    make_chart(
        "m6_escaped_money",
        "Escaped labelled money by M6 mode",
        "Final-detector results; each labelled laundering transaction counted at most once",
        labels,
        [("Escaped amount", [m6[m]["escaped_labeled_amount"] for m in modes])],
        "Amount",
        lambda v: f"₹{v/1e9:.1f}B",
    )
    model = read_json(ROOT / "event_time_v2/comparison_metrics.json")["event_time_v1"]["splits"]
    split_names = ["Train", "Validation", "Development", "Holdout"]
    split_keys = ["train", "validation", "development", "confirmation_holdout"]
    make_chart(
        "model_v1_precision_recall",
        "Event-time v1 model precision and recall",
        "Existing locked-threshold results; release remains manual_review_only",
        split_names,
        [("Precision", [100*model[k]["precision"] for k in split_keys]), ("Recall", [100*model[k]["recall"] for k in split_keys])],
        "Percent",
        lambda v: f"{v:.1f}%",
        100,
    )
    replay = read_json(ROOT / "event_time/benchmarks/replay_full_no_pacing_rules_final_20261103.json")
    make_chart(
        "replay_latency",
        "Full rules replay processing latency",
        "Decision latency excludes intentional pacing, HTTP delivery, browser rendering, and time-to-flag",
        ["p50", "p95", "p99"],
        [("Milliseconds", [replay["processing_latency_p50_ms"], replay["processing_latency_p95_ms"], replay["processing_latency_p99_ms"]])],
        "Milliseconds",
        lambda v: f"{v:.4f}",
    )
    make_chart(
        "replay_throughput",
        "Full rules replay throughput",
        "No-pacing wall-clock measurement on the full ordered mapping",
        ["Rows per second"],
        [("Throughput", [replay["throughput_events_per_second"]])],
        "Rows per second",
        lambda v: f"{v:,.0f}",
    )
    make_chart(
        "replay_wall_clock",
        "Full rules replay wall-clock runtime",
        "No-pacing wall-clock measurement on the full ordered mapping",
        ["Runtime"],
        [("Seconds", [replay["wall_clock_runtime_seconds"]])],
        "Seconds",
        lambda v: f"{v:.1f}",
    )


if __name__ == "__main__":
    main()
