"""Chert CLI.

    python -m chert rung1        the three-way comparison, two seeds, motifs
    python -m chert grid NAME    tile sweep over one corpus entry
    python -m chert sample N     N blind random candidates
    python -m chert eye          draw a corpus schedule
    python -m chert plot F       re-draw a saved run without re-measuring
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import random
import statistics
import time
from pathlib import Path

from . import calibrate, eye, gen, landscape, motif, runner, terrain
from .isa import Candidate, Measurement, Op

RESULTS = Path(__file__).resolve().parent.parent / "results"


def _rehydrate_candidate(row: dict) -> Candidate:
    if "chains" in row:
        chains = tuple(
            tuple(
                Op(o["kind"], o["dst"], tuple(o["args"]), o.get("param", ""))
                for o in ch
            )
            for ch in row["chains"]
        )
        return Candidate(width=row["width"], tile=row["tile"], chains=chains)
    # legacy single-chain format
    ops = tuple(Op(o["kind"], o["dst"], tuple(o["args"])) for o in row["ops"])
    return Candidate(width=row["width"], tile=row["tile"], chains=(ops,))


def _rehydrate(path: Path) -> list[Measurement]:
    payload = json.loads(path.read_text())
    out = []
    for row in payload["measurements"]:
        out.append(
            Measurement(
                candidate=_rehydrate_candidate(row),
                textbook_ns=row["textbook_ns"],
                scheduled_ns=row.get("scheduled_ns", row.get("tiled_ns", 0.0)),
                ceiling_ns=row.get("ceiling_ns", 0.0),
            )
        )
    return out


def _save(ms: list[Measurement], name: str, title: str, extra: dict | None = None) -> None:
    RESULTS.mkdir(parents=True, exist_ok=True)
    payload = {
        "generated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "measurements": [m.as_dict() for m in ms],
    }
    if extra:
        payload.update(extra)
    (RESULTS / f"{name}.json").write_text(json.dumps(payload, indent=2))
    terrain.render(ms, title=title, out=RESULTS / f"{name}.svg")
    print(f"  wrote results/{name}.json and results/{name}.svg")


def _row(m: Measurement, peak: float | None = None) -> str:
    flag = "*" if peak and m.suspect(peak) else " "
    return (
        f"{flag} {m.candidate.tile:>7} {len(m.candidate.chains):>2}ch {m.candidate.n_ops:>3}op "
        f"{m.candidate.working_set_bytes / 1024:>7.0f}K "
        f"{m.textbook_ns / 1e6:>8.2f} {m.scheduled_ns / 1e6:>8.2f} {m.ceiling_ns / 1e6:>8.2f} "
        f"{m.speedup:>6.2f}x {m.ceiling_ratio:>7.2f}"
    )


def _header() -> str:
    return (
        f"  {'':1}{'tile':>7} {'chn':>4} {'ops':>5} {'set':>8} "
        f"{'book ms':>8} {'sched ms':>8} {'ceil ms':>8} {'vs book':>7} {'vs ceil':>7}"
    )


def cmd_rung1(args) -> None:
    """The comparison the programme actually needs: A vs B vs C, two seeds."""
    cal = calibrate.calibrate()
    peak = cal["peak_gbs"]
    print(f"machine: streaming read {cal['stream_read_gbs']} GB/s, "
          f"ceiling assumed for a kernel {peak} GB/s\n")

    corpus = gen.CORPUS
    if args.problem:
        corpus = tuple(p for p in corpus if p.name == args.problem)
    if args.width:
        corpus = tuple(dataclasses.replace(p, width=args.width) for p in corpus)

    print(f"rung 1 — {len(corpus)} problem(s), {args.n} blind candidates per seed, "
          f"seeds {args.seeds}, {args.runs} runs x {args.reps} reps\n")

    summary: dict = {"runs": args.runs, "reps": args.reps, "calibration": cal, "problems": {}}

    for prob in corpus:
        print(f"== {prob.name} (width {prob.width:,}, {sum(len(c) for c in prob.chains)} ops) ==")
        per_seed: dict[int, list[Measurement]] = {}

        for seed in args.seeds:
            rng = random.Random(seed)
            cands = [gen.random_candidate(rng, prob) for _ in range(args.n)]
            ms = runner.measure_many(cands, runs=args.runs, reps=args.reps, churn=args.churn)
            per_seed[seed] = ms
            _save(ms, f"rung1-{prob.name}-seed{seed}",
                  f"{prob.name}, blind sample seed {seed}, {len(ms)} candidates")

        raw = [m for ms in per_seed.values() for m in ms]
        suspects = [m for m in raw if m.suspect(peak)]
        allms = [m for m in raw if not m.suspect(peak)]
        if suspects:
            print(f"  ! {len(suspects)} candidate(s) flagged: implied traffic above the "
                  f"machine's {peak} GB/s ceiling, excluded from every figure below")

        if not allms:
            print("  nothing survived the physics check — no figures reported\n")
            continue

        best = max(allms, key=lambda m: m.speedup)
        speedups = [m.speedup for m in allms]
        ceil_ratios = [m.ceiling_ratio for m in allms if m.ceiling_ns]

        print(_header())
        for m in sorted(allms, key=lambda m: m.speedup, reverse=True)[:5]:
            print(_row(m, peak))

        conv = {}
        if len(args.seeds) >= 2:
            a, b = per_seed[args.seeds[0]], per_seed[args.seeds[1]]
            conv = motif.convergence(a, b)
            print(f"  convergence seed{args.seeds[0]} vs seed{args.seeds[1]}: "
                  f"{conv['shared']}/{conv['top_k']} shared top-quartile shapes "
                  f"(jaccard {conv['jaccard']:.2f})")

        mot = motif.corpus_motifs(allms, n=3)
        print("  recurring motifs among the better half:")
        print(motif.format_motifs(mot))
        kpi = motif.bias_kpi(allms)
        idio = motif.idiom_kpi(allms)
        land = landscape.report(allms)
        print(f"  bias KPI: {kpi['ratio']:.2f} of recurring structure is the human "
              f"concept 'map' ({kpi['elementwise']}/{kpi['occurrences']} occurrences)")
        print(f"  idiom distance: {idio['ratio']:.2f} of recurring structure matches a "
              f"known human idiom ({idio['matched']}/{idio['occurrences']}); "
              f"seen {', '.join(idio.get('idioms_seen') or ['none'])}")
        d, r = land["degeneracy"], land["ruggedness"]
        print(f"  fold: {d['distinct_near_best']} distinct shapes within 5% of best "
              f"({d['ratio']:.2f} degeneracy), step-1 cost spread {r['step1_spread']:.3f} "
              f"vs far {r['far_spread']:.3f} (ruggedness {r['ratio']:.2f}), "
              f"pure-map {land['pure_map_fraction']:.2f}")

        print(f"  median speedup {statistics.median(speedups):.2f}x, "
              f"best {best.speedup:.2f}x at tile {best.candidate.tile}, "
              f"{len(best.candidate.chains)} chains")
        if ceil_ratios:
            print(f"  vs hand-tuned ceiling: median {statistics.median(ceil_ratios):.2f} "
                  f"(1.00 = matched, <1.00 = beat it)\n")

        summary["problems"][prob.name] = {
            "n_measured": len(allms),
            "n_flagged": len(suspects),
            "best_speedup": best.speedup,
            "median_speedup": statistics.median(speedups),
            "median_ceiling_ratio": statistics.median(ceil_ratios) if ceil_ratios else None,
            "best_tile": best.candidate.tile,
            "best_chains": len(best.candidate.chains),
            "best_implied_gbs": best.implied_gbs,
            "convergence": conv,
            "bias_kpi": kpi,
            "idiom_kpi": idio,
            "landscape": land,
            "motifs": [{"gram": list(g), "count": c} for g, c in mot.most_common(8)],
        }

    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "rung1-summary.json").write_text(json.dumps(summary, indent=2))
    print("wrote results/rung1-summary.json")


def cmd_grid(args) -> None:
    prob = gen.problem(args.problem)
    if args.width:
        prob = dataclasses.replace(prob, width=args.width)
    cands = gen.grid_candidates(prob)
    print(f"sweeping {len(cands)} tilings of {prob.name}\n")
    ms = runner.measure_many(cands, runs=args.runs, reps=args.reps, churn=args.churn)
    print(_header())
    for m in sorted(ms, key=lambda m: m.speedup, reverse=True):
        print(_row(m))
    _save(ms, f"grid-{prob.name}", f"tile sweep, {prob.name}, measured on real hardware")


def cmd_sample(args) -> None:
    prob = gen.problem(args.problem)
    if args.width:
        prob = dataclasses.replace(prob, width=args.width)
    rng = random.Random(args.seed)
    cands = [gen.random_candidate(rng, prob) for _ in range(args.n)]
    print(f"sampling {args.n} blind candidates from {prob.name} (seed {args.seed})\n")
    ms = runner.measure_many(cands, runs=args.runs, reps=args.reps, churn=args.churn)
    print(_header())
    for m in sorted(ms, key=lambda m: m.speedup, reverse=True)[:20]:
        print(_row(m))
    _save(ms, f"sample-{prob.name}-{args.seed}",
          f"blind sample, {prob.name}, seed {args.seed}")


def cmd_eye(args) -> None:
    prob = gen.problem(args.problem)
    if args.width:
        prob = dataclasses.replace(prob, width=args.width)
    cand = prob.textbook()
    if args.split > 1:
        cand = gen.split_chains(prob, args.split)
    out = RESULTS / f"eye-{prob.name}-{len(cand.chains)}ch.svg"
    eye.render(cand, title=f"{prob.name} — {len(cand.chains)} chain(s), tile {cand.tile}",
               out=out)
    print(f"wrote {out.relative_to(RESULTS.parent)}")


def cmd_plot(args) -> None:
    path = RESULTS / args.name
    ms = _rehydrate(path)
    out = path.with_suffix(".svg")
    terrain.render(ms, title=f"{path.stem} — {len(ms)} candidates", out=out)
    print(f"wrote {out.relative_to(RESULTS.parent)}")


def cmd_landscape(args) -> None:
    """Ask the folding questions about runs already measured."""
    names = args.names or sorted(p.name for p in RESULTS.glob("rung1-*seed*.json"))
    if not names:
        print("no runs found in results/ — run `python3 -m chert rung1 --churn` first")
        return

    by_problem: dict[str, list[list]] = {}
    skipped = []
    for name in names:
        try:
            ms = _rehydrate(RESULTS / name)
        except (ValueError, KeyError) as exc:
            # a file written before a representation change is not readable under
            # the current rules; say so rather than silently dropping it
            skipped.append(f"{name} ({exc})")
            continue
        stem = name[:-5].split("-seed")[0]
        by_problem.setdefault(stem, []).append(ms)
    if skipped:
        print(f"skipped {len(skipped)} unreadable result file(s):")
        for line in skipped[:4]:
            print(f"  - {line}")
        print("  (re-run `python3 -m chert rung1 --churn` to regenerate)")
        print()

    for prob, runs in sorted(by_problem.items()):
        flat = [m for run in runs for m in run]
        if not flat:
            continue
        land = landscape.report(flat)
        d, r = land["degeneracy"], land["ruggedness"]
        print(f"== {prob} ({len(flat)} candidates, {len(runs)} seed(s))")
        print(f"   degeneracy: {d['distinct_near_best']} distinct shapes within 5% of best "
              f"of {d['n_near_best']} near-best  -> {d['ratio']:.2f}")
        print(f"   ruggedness: one-edit cost spread {r['step1_spread']:.3f} vs far-pair "
              f"{r['far_spread']:.3f}  -> {r['ratio']:.2f}")
        print(f"   pure map:   {land['pure_map_fraction']:.2f} of candidates never move "
              f"data between lanes")
        if len(runs) >= 2:
            st = landscape.basin_stability(runs[0], runs[1])
            print(f"   basin stability across seeds: {st['shared']}/{st['top_k']} shared "
                  f"(jaccard {st['jaccard']:.2f})")
        print()

    out = RESULTS / "landscape.json"
    out.write_text(json.dumps(
        {k: landscape.report([m for run in v for m in run]) for k, v in by_problem.items()},
        indent=2,
    ))
    print("wrote results/landscape.json")


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="chert")
    sub = ap.add_subparsers(dest="cmd", required=True)

    common = dict(runs=5, reps=10)

    r = sub.add_parser("rung1", help="three-way comparison, two seeds, motifs")
    r.add_argument("--n", type=int, default=16)
    r.add_argument("--seeds", type=int, nargs="+", default=[1, 2])
    r.add_argument("--problem", default=None)
    r.add_argument("--width", type=int, default=None)
    r.add_argument("--runs", type=int, default=common["runs"])
    r.add_argument("--reps", type=int, default=common["reps"])
    r.add_argument("--churn", action="store_true",
                    help="make every operand change each repetition, so nothing can hide in cache")
    r.set_defaults(func=cmd_rung1)

    g = sub.add_parser("grid", help="tile sweep over one corpus entry")
    g.add_argument("problem", nargs="?", default="wide-8buf")
    g.add_argument("--width", type=int, default=None)
    g.add_argument("--runs", type=int, default=common["runs"])
    g.add_argument("--reps", type=int, default=common["reps"])
    g.add_argument("--churn", action="store_true",
                    help="make every operand change each repetition, so nothing can hide in cache")
    g.set_defaults(func=cmd_grid)

    s = sub.add_parser("sample", help="blind random candidates")
    s.add_argument("n", type=int, nargs="?", default=16)
    s.add_argument("--seed", type=int, default=1)
    s.add_argument("--problem", default="wide-8buf")
    s.add_argument("--width", type=int, default=None)
    s.add_argument("--runs", type=int, default=common["runs"])
    s.add_argument("--reps", type=int, default=common["reps"])
    s.add_argument("--churn", action="store_true",
                    help="make every operand change each repetition, so nothing can hide in cache")
    s.set_defaults(func=cmd_sample)

    e = sub.add_parser("eye", help="draw a corpus schedule")
    e.add_argument("problem", nargs="?", default="wide-8buf")
    e.add_argument("--split", type=int, default=1)
    e.add_argument("--width", type=int, default=None)
    e.set_defaults(func=cmd_eye)

    pl = sub.add_parser("plot", help="re-draw a saved run without re-measuring")
    pl.add_argument("name", help="file in results/, e.g. rung1-wide-8buf-seed1.json")
    pl.set_defaults(func=cmd_plot)

    lc = sub.add_parser("landscape", help="folding view over saved runs (no re-measuring)")
    lc.add_argument("names", nargs="*", help="files in results/; default: all rung1-*")
    lc.set_defaults(func=cmd_landscape)

    cb = sub.add_parser("calibrate", help="measure this machine's streaming bandwidth")
    cb.add_argument("--force", action="store_true")
    cb.set_defaults(func=lambda a: print(json.dumps(calibrate.calibrate(a.force), indent=2)))

    args = ap.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()