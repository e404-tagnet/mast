"""The eye — you cannot steer what you cannot see.

A candidate is drawn as a dependency diagram: operations in schedule order left
to right, buffers as horizontal lanes, edges as data dependencies. This is a
plan and section drawing, not source code. The point is that the *shape* becomes
visible, because the shape is the only thing under discussion.
"""

from __future__ import annotations

from pathlib import Path

from .isa import BUFFERS, Candidate

PAD_X = 56
PAD_TOP = 84
LANE_H = 46
COL_W = 74
NODE_W = 40
NODE_H = 24

BACKGROUND = "#1e1e2e"
LANE = "#181825"
GRID = "#313244"
TEXT = "#cdd6f4"
DIM = "#6c7086"
ACCENT = "#89dceb"
TEAL = "#94e2d5"
MAUVE = "#cba6f7"
PEACH = "#fab387"

KIND_COLOR = {"add": TEAL, "sub": ACCENT, "mul": MAUVE, "fma": PEACH}


def _lane_y(buffer: str) -> float:
    return PAD_TOP + BUFFERS.index(buffer) * LANE_H + LANE_H / 2


def _node_x(i: int) -> float:
    return PAD_X + i * COL_W


def render(cand: Candidate, title: str = "", out: str | Path | None = None) -> str:
    n = len(cand.ops)
    width = PAD_X * 2 + max(n, 1) * COL_W
    height = PAD_TOP + len(BUFFERS) * LANE_H + 40

    parts: list[str] = []
    parts.append(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" font-family="ui-monospace, monospace">'
    )
    parts.append(f'<rect width="{width}" height="{height}" fill="{BACKGROUND}"/>')

    # lanes, one per buffer
    for b in BUFFERS:
        y = _lane_y(b) - LANE_H / 2
        parts.append(f'<rect x="0" y="{y:.1f}" width="{width}" height="{LANE_H}" fill="{LANE}"/>')
        parts.append(
            f'<text x="14" y="{_lane_y(b) + 5:.1f}" fill="{DIM}" font-size="13">{b}</text>'
        )
        parts.append(
            f'<line x1="{PAD_X - 8}" y1="{_lane_y(b):.1f}" x2="{width - PAD_X + 8}" '
            f'y2="{_lane_y(b):.1f}" stroke="{GRID}" stroke-width="1"/>'
        )

    # dependency edges: for each operand, find the last earlier op that wrote it
    last_writer: dict[str, int] = {}
    for i, op in enumerate(cand.ops):
        for src in op.args:
            j = last_writer.get(src)
            if j is None:
                continue
            x1 = _node_x(j) + NODE_W / 2
            y1 = _lane_y(cand.ops[j].dst)
            x2 = _node_x(i) - NODE_W / 2
            y2 = _lane_y(src)
            mx = (x1 + x2) / 2
            parts.append(
                f'<path d="M{x1:.1f},{y1:.1f} C{mx:.1f},{y1:.1f} {mx:.1f},{y2:.1f} '
                f'{x2:.1f},{y2:.1f}" fill="none" stroke="{GRID}" stroke-width="1.2" '
                f'opacity="0.85"/>'
            )
        last_writer[op.dst] = i

    # nodes
    for i, op in enumerate(cand.ops):
        x = _node_x(i)
        y = _lane_y(op.dst)
        color = KIND_COLOR.get(op.kind, TEXT)
        parts.append(
            f'<rect x="{x - NODE_W / 2:.1f}" y="{y - NODE_H / 2:.1f}" width="{NODE_W}" '
            f'height="{NODE_H}" rx="5" fill="{BACKGROUND}" stroke="{color}" stroke-width="1.6"/>'
        )
        parts.append(
            f'<text x="{x:.1f}" y="{y + 4:.1f}" fill="{color}" font-size="11" '
            f'text-anchor="middle">{op.kind}</text>'
        )

    # chain boundaries: the partition is the point of the representation, so show it
    idx = 0
    for ci, chain in enumerate(cand.chains):
        if ci:
            bx = (_node_x(idx - 1) + _node_x(idx)) / 2
            parts.append(
                f'<line x1="{bx:.1f}" y1="{PAD_TOP - 16}" x2="{bx:.1f}" '
                f'y2="{height - 24}" stroke="{ACCENT}" stroke-width="1" '
                f'stroke-dasharray="4 5" opacity="0.5"/>'
            )
        mid = (_node_x(idx) + _node_x(idx + len(chain) - 1)) / 2
        parts.append(
            f'<text x="{mid:.1f}" y="{PAD_TOP - 22}" fill="{ACCENT}" font-size="11" '
            f'text-anchor="middle">chain {ci} · {len(chain)} ops</text>'
        )
        idx += len(chain)

    # header
    parts.append(
        f'<text x="{PAD_X}" y="30" fill="{TEXT}" font-size="15">{title or "chert candidate"}</text>'
    )
    parts.append(
        f'<text x="{PAD_X}" y="52" fill="{DIM}" font-size="12">'
        f"{n} ops · tile {cand.tile} · width {cand.width} · "
        f"working set {cand.working_set_bytes / 1024:.0f} KiB/tile · "
        f"{len(cand.touched)} buffers</text>"
    )
    parts.append("</svg>")

    svg = "\n".join(parts)
    if out is not None:
        p = Path(out)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(svg)
    return svg
