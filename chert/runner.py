"""The stopwatch. Real hardware only — never a simulated cost model.

A simulated judge is a human guess about what is expensive, and a search will
optimise that guess with great enthusiasm while the real machine disagrees.
So every number here comes from an actual executed binary, compiled with the
same flags a human would use.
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


def _slug(cand: Candidate) -> str:
    key = repr(cand.signature()).encode()
    return hashlib.sha256(key).hexdigest()[:16]


def build(cand: Candidate, reps: int = 20) -> Path:
    """Emit C, compile it, return the binary path. Reuses previously built ones."""
    CACHE.mkdir(parents=True, exist_ok=True)
    stem = _slug(cand)
    src = CACHE / f"{stem}.c"
    exe = CACHE / f"{stem}.bin"
    if exe.exists():
        return exe
    src.write_text(emit_program(cand, reps=reps))
    cmd = [CC, *CFLAGS, "-o", str(exe), str(src), "-lm"]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"compile failed for {stem}:\n{proc.stderr[:2000]}")
    return exe


def _run_once(exe: Path) -> tuple[float, float]:
    proc = subprocess.run([str(exe)], capture_output=True, text=True, timeout=300)
    if proc.returncode != 0:
        raise RuntimeError(f"execution failed:\n{proc.stderr[:2000]}")
    for line in proc.stdout.splitlines():
        if line.startswith("RESULT"):
            _, tb, tl = line.split()
            return float(tb), float(tl)
    raise RuntimeError(f"no RESULT line in output: {proc.stdout[:500]!r}")


def measure(cand: Candidate, runs: int = 9, reps: int = 20) -> Measurement:
    """Compile, execute `runs` times, return the median of each timing.

    Median, not mean and not best: the fastest run is luck, and a single slow
    run is a noisy neighbour. Medians on a shared machine are the honest figure.
    """
    exe = build(cand, reps=reps)
    textbook, tiled = [], []
    for _ in range(runs):
        tb, tl = _run_once(exe)
        textbook.append(tb)
        tiled.append(tl)
        time.sleep(0.002)  # let the CPU settle between launches
    tb = statistics.median(textbook)
    tl = statistics.median(tiled)
    return Measurement(
        candidate=cand,
        textbook_ns=tb,
        tiled_ns=tl,
        speedup=(tb / tl) if tl else float("inf"),
        checksum=0.0,
    )


def measure_many(cands, runs: int = 9, reps: int = 20, progress=None):
    out = []
    for i, cand in enumerate(cands):
        try:
            out.append(measure(cand, runs=runs, reps=reps))
        except RuntimeError as exc:  # a candidate that will not compile is data too
            print(f"  ! skipped candidate {i}: {exc}")
            continue
        if progress:
            progress(i, len(cands), out[-1])
    return out
