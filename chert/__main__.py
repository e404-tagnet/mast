"""Chert CLI.

    python -m chert grid      tile sweep over one fixed schedule
    python -m chert sample N  N blind random candidates
    python -m chert eye       draw the textbook schedule
"""

from __future__ import annotations

import argparse
import json
import random
import time
from pathlib import Path

from . import eye, gen, runner, terrain

RESULTS = Path(__file__).resolve().parent.parent / "results"


def _report(ms) -> None:
    ms = sorted(ms, key=lambda m: m.speedup, reverse=True)
    print(f"{'tile':>9} {'ops':>4} {'set KiB':>9} {'textbook ms':>12} {'tiled ms':>10} {'speedup':>8}")
    for m in ms:
        print(
            f"{m.candidate.tile:>9} {len(m.candidate.ops):>4} "
            f"{m.candidate.working_set_bytes / 1024:>9.0f} "
            f"{m.textbook_ns / 1e6:>12.3f} {m.tiled_ns / 1e6:>10.3f} "
            f"{m.speedup:>7.2f}x"
        )


def _save(ms, name: str, title: str) -> None:
    RESULTS.mkdir(parents=True, exist_ok=True)
    payload = {
        "generated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "measurements": [m.as_dict() for m in ms],
    }
    (RESULTS / f"{name}.json").write_text(json.dumps(payload, indent=2))
    terrain.render(ms, title=title, out=RESULTS / f"{name}.svg")
    print(f"\nwrote results/{name}.json and results/{name}.svg")


def cmd_grid(args) -> None:
    cands = gen.grid_candidates(args.ops)
    print(f"sweeping {len(cands)} tilings of one fixed {args.ops}-op schedule, {args.runs} runs each\n")
    ms = runner.measure_many(cands, runs=args.runs, reps=args.reps)
    _report(ms)
    _save(ms, "grid", f"tile sweep, {args.ops} ops, measured on real hardware")


def cmd_sample(args) -> None:
    rng = random.Random(args.seed)
    cands = [gen.random_candidate(rng, args.ops) for _ in range(args.n)]
    print(f"sampling {args.n} blind candidates (seed {args.seed}), {args.runs} runs each\n")
    ms = runner.measure_many(cands, runs=args.runs, reps=args.reps)
    _report(ms[:20])
    _save(ms, f"sample-{args.seed}", f"blind sample, seed {args.seed}, {args.n} candidates")


def cmd_eye(args) -> None:
    cand = gen.textbook_candidate(args.ops)
    eye.render(cand, title="textbook schedule (full-width, one pass per op)",
               out=RESULTS / "eye-textbook.svg")
    print("wrote results/eye-textbook.svg")


def cmd_plot(args) -> None:
    """Re-draw a saved run without re-measuring. Numbers unchanged; only the view."""
    from .isa import Candidate, Measurement, Op

    path = RESULTS / args.name
    payload = json.loads(path.read_text())
    ms = []
    for row in payload["measurements"]:
        cand = Candidate(
            width=row["width"],
            tile=row["tile"],
            ops=tuple(Op(o["kind"], o["dst"], tuple(o["args"])) for o in row["ops"]),
        )
        ms.append(
            Measurement(
                candidate=cand,
                textbook_ns=row["textbook_ns"],
                tiled_ns=row["tiled_ns"],
                speedup=row["speedup"],
                checksum=row.get("checksum", 0.0),
            )
        )
    out = path.with_suffix(".svg")
    terrain.render(ms, title=f"{path.stem} — {len(ms)} candidates", out=out)
    print(f"wrote {out.relative_to(RESULTS.parent)}")



def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="chert")
    sub = ap.add_subparsers(dest="cmd", required=True)

    g = sub.add_parser("grid", help="tile sweep over one fixed schedule")
    g.add_argument("--ops", type=int, default=10)
    g.add_argument("--runs", type=int, default=9)
    g.add_argument("--reps", type=int, default=20)
    g.set_defaults(func=cmd_grid)

    s = sub.add_parser("sample", help="blind random candidates")
    s.add_argument("n", type=int, nargs="?", default=24)
    s.add_argument("--seed", type=int, default=1)
    s.add_argument("--ops", type=int, default=None)
    s.add_argument("--runs", type=int, default=9)
    s.add_argument("--reps", type=int, default=20)
    s.set_defaults(func=cmd_sample)

    e = sub.add_parser("eye", help="draw the textbook schedule")
    e.add_argument("--ops", type=int, default=10)
    e.set_defaults(func=cmd_eye)

    pl = sub.add_parser("plot", help="re-draw a saved run without re-measuring")
    pl.add_argument("name", help="file in results/, e.g. sample-1.json")
    pl.set_defaults(func=cmd_plot)

    args = ap.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
