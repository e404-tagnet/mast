"""The stopwatch. Real hardware only — never a simulated cost model.

A simulated judge is a human guess about what is expensive, and a search will
optimise that guess with great enthusiasm while the real machine disagrees.
Every number here comes from an actually executed binary, compiled with the same
flags a person would use.
"""

from __future__ import annotations

import hashlib
import statistics
import subprocess
import time
from pathlib import Path

from .emit import emit_program
from .isa import Candidate, Measurement

CACHE = Path(__file__).resolve().parent.parent / ".cache" / "build"
CC = "gcc"
CFLAGS = ("-O3", "-march=native", "-ffp-contract=fast")


def _slug(cand: Candidate, reps: int, churn: bool) -> str:
    """Identity of a *build*, not just of a candidate.

    Repetition count and the churn switch are both part of the emitted source, so
    both have to be part of the key: keyed on the candidate alone, a binary built
    for one configuration gets silently reused for another.
    """
    key = repr((cand.signature(), reps, churn)).encode()
    return hashlib.sha256(key).hexdigest()[:16]


def build(cand: Candidate, reps: int = 20, warmup: int = 2, churn: bool = False) -> Path:
    """Emit C, compile it, return the binary path. Reuses previously built ones."""
    CACHE.mkdir(parents=True, exist_ok=True)
    stem = _slug(cand, reps, churn)
    src = CACHE / f"{stem}.c"
    exe = CACHE / f"{stem}.bin"
    if exe.exists():
        return exe
    src.write_text(emit_program(cand, reps=reps, warmup=warmup, churn=churn))
    cmd = [CC, *CFLAGS, "-o", str(exe), str(src), "-lm"]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"compile failed for {stem}:\n{proc.stderr[:2000]}")
    return exe


def _run_once(exe: Path) -> tuple[float, float, float]:
    proc = subprocess.run([str(exe)], capture_output=True, text=True, timeout=600)
    if proc.returncode == 3:
        raise RuntimeError(
            "the three variants disagree on the answer — a fast wrong answer is a bug"
        )
    if proc.returncode != 0:
        raise RuntimeError(f"execution failed:\n{proc.stderr[:2000]}")
    for line in proc.stdout.splitlines():
        if line.startswith("RESULT"):
            _, tb, sc, ce = line.split()
            return float(tb), float(sc), float(ce)
    raise RuntimeError(f"no RESULT line in output: {proc.stdout[:500]!r}")


def measure(
    cand: Candidate, runs: int = 5, reps: int = 10, churn: bool = False
) -> Measurement:
    """Compile, execute `runs` times, take the median of each of the three timings.

    Median, not mean and not best: the fastest run is luck and one slow run is a
    noisy neighbour. Medians on a shared machine are the honest figure.
    """
    exe = build(cand, reps=reps, churn=churn)
    tb, sc, ce = [], [], []
    for _ in range(runs):
        a, b, c = _run_once(exe)
        tb.append(a)
        sc.append(b)
        ce.append(c)
        time.sleep(0.002)  # let the CPU settle between launches
    return Measurement(
        candidate=cand,
        textbook_ns=statistics.median(tb),
        scheduled_ns=statistics.median(sc),
        ceiling_ns=statistics.median(ce),
    )


def measure_many(cands, runs: int = 5, reps: int = 10, churn: bool = False, progress=None):
    out = []
    for i, cand in enumerate(cands):
        try:
            out.append(measure(cand, runs=runs, reps=reps, churn=churn))
        except RuntimeError as exc:  # a candidate that will not compile is data too
            print(f"  ! skipped candidate {i}: {exc}")
            continue
        if progress:
            progress(i, len(cands), out[-1])
    return out
