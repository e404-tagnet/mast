"""The site plan — the search landscape, drawn.

One dot per candidate. Horizontal axis: bytes touched before moving on (log).
Vertical axis: measured speed relative to the textbook version. This is the
picture you cannot get from introspection: where do machine-shaped schedules
actually land, and is there anywhere humans never stand?
"""

from __future__ import annotations

import math
from pathlib import Path

from .isa import Measurement

W, H = 960, 560
PAD_L, PAD_R, PAD_T, PAD_B = 92, 178, 72, 74

BACKGROUND = "#1e1e2e"
PLOT = "#181825"
GRID = "#313244"
TEXT = "#cdd6f4"
DIM = "#6c7086"
ACCENT = "#89dceb"
GREEN = "#a6e3a1"
RED = "#f38ba8"
PEACH = "#fab387"


def render(ms: list[Measurement], title: str = "", out: str | Path | None = None) -> str:
    if not ms:
        raise ValueError("nothing to plot")

    xs = [math.log10(max(m.candidate.working_set_bytes, 1024)) for m in ms]
    ys = [m.speedup for m in ms]
    x0, x1 = min(xs), max(xs)
    y0, y1 = min(min(ys), 1.0), max(max(ys), 1.0)
    if x1 - x0 < 1e-9:
        x0, x1 = x0 - 0.5, x0 + 0.5
    if y1 - y0 < 1e-9:
        y0, y1 = y0 - 0.5, y0 + 0.5
    ys_pad = (y1 - y0) * 0.12
    y0, y1 = y0 - ys_pad, y1 + ys_pad

    plot_w = W - PAD_L - PAD_R
    plot_h = H - PAD_T - PAD_B

    def px(x: float) -> float:
        return PAD_L + (x - x0) / (x1 - x0) * plot_w

    def py(y: float) -> float:
        return PAD_T + plot_h - (y - y0) / (y1 - y0) * plot_h

    p: list[str] = []
    p.append(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" '
        f'viewBox="0 0 {W} {H}" font-family="ui-monospace, monospace">'
    )
    p.append(f'<rect width="{W}" height="{H}" fill="{BACKGROUND}"/>')
    p.append(
        f'<rect x="{PAD_L}" y="{PAD_T}" width="{plot_w}" height="{plot_h}" fill="{PLOT}"/>'
    )

    # y gridlines + labels
    step = max(0.25, round((y1 - y0) / 6 * 4) / 4)
    v = math.floor(y0 / step) * step
    while v <= y1:
        if v >= y0:
            y = py(v)
            dash = "" if abs(v - 1.0) < 1e-9 else ' stroke-dasharray="3 4"'
            p.append(
                f'<line x1="{PAD_L}" y1="{y:.1f}" x2="{PAD_L + plot_w}" y2="{y:.1f}" '
                f'stroke="{GRID}" stroke-width="1"{dash}/>'
            )
            p.append(
                f'<text x="{PAD_L - 12}" y="{y + 4:.1f}" fill="{DIM}" font-size="12" '
                f'text-anchor="end">{v:.2f}x</text>'
            )
        v += step

    # baseline at 1.0x — where the textbook version sits
    ybase = py(1.0)
    p.append(
        f'<line x1="{PAD_L}" y1="{ybase:.1f}" x2="{PAD_L + plot_w}" y2="{ybase:.1f}" '
        f'stroke="{RED}" stroke-width="1.6" opacity="0.8"/>'
    )
    p.append(
        f'<text x="{PAD_L + plot_w - 8}" y="{ybase - 8:.1f}" fill="{RED}" font-size="12" '
        f'text-anchor="end">textbook baseline 1.00x</text>'
    )

    # x ticks: log10 of bytes
    for e in range(int(math.floor(x0)), int(math.ceil(x1)) + 1):
        if not (x0 <= e <= x1):
            continue
        x = px(e)
        p.append(
            f'<line x1="{x:.1f}" y1="{PAD_T}" x2="{x:.1f}" y2="{PAD_T + plot_h}" '
            f'stroke="{GRID}" stroke-width="1" stroke-dasharray="2 6"/>'
        )
        kib = (10 ** e) / 1024
        if kib < 1024:
            label = f"{kib:.0f} KiB"
        elif kib < 1024 * 1024:
            label = f"{kib / 1024:.0f} MiB"
        else:
            label = f"{kib / (1024 * 1024):.1f} GiB"
        p.append(
            f'<text x="{x:.1f}" y="{PAD_T + plot_h + 22}" fill="{DIM}" font-size="12" '
            f'text-anchor="middle">{label}</text>'
        )

    # points
    for m, x, y in zip(ms, xs, ys):
        cx, cy = px(x), py(y)
        color = GREEN if m.speedup >= 1.0 else PEACH
        r = 5 + min(len(m.candidate.ops), 16) * 0.28
        p.append(
            f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" fill="{color}" '
            f'fill-opacity="0.55" stroke="{color}" stroke-width="1.2"/>'
        )

    # best point callout
    best = max(ms, key=lambda m: m.speedup)
    bx, by = px(math.log10(max(best.candidate.working_set_bytes, 1024))), py(best.speedup)
    p.append(
        f'<text x="{bx + 12:.1f}" y="{by - 10:.1f}" fill="{GREEN}" font-size="12">'
        f"best {best.speedup:.2f}x · tile {best.candidate.tile}</text>"
    )

    # titles
    p.append(
        f'<text x="{PAD_L}" y="34" fill="{TEXT}" font-size="17">{title or "chert terrain"}</text>'
    )
    p.append(
        f'<text x="{PAD_L}" y="{PAD_T + plot_h + 50}" fill="{DIM}" font-size="13">'
        f"working set per tile (log) — dots are candidates, radius = op count</text>"
    )
    p.append(
        f'<text x="{PAD_L - 70}" y="{PAD_T - 16}" fill="{DIM}" font-size="13">'
        f"speed vs textbook</text>"
    )
    p.append(
        f'<text x="{W - PAD_R + 16}" y="{PAD_T + 18}" fill="{DIM}" font-size="12">'
        f"{len(ms)} candidates</text>"
    )
    p.append(
        f'<text x="{W - PAD_R + 16}" y="{PAD_T + 38}" fill="{GREEN}" font-size="12">'
        f"≥1x: {sum(1 for m in ms if m.speedup >= 1.0)}</text>"
    )
    p.append(
        f'<text x="{W - PAD_R + 16}" y="{PAD_T + 58}" fill="{PEACH}" font-size="12">'
        f"&lt;1x: {sum(1 for m in ms if m.speedup < 1.0)}</text>"
    )
    p.append("</svg>")

    svg = "\n".join(p)
    if out is not None:
        q = Path(out)
        q.parent.mkdir(parents=True, exist_ok=True)
        q.write_text(svg)
    return svg
