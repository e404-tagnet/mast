"""Calibration — teach the instrument what this machine can actually do.

A measurement that implies more memory traffic than the hardware can carry is not
a fast schedule. It is a broken measurement, and it must be flagged rather than
reported. So the harness measures the machine's own streaming bandwidth once, and
every result is checked against it.

Both probes accumulate into a plain local and consume the result *after* the
timed region. A `volatile` accumulator inside the loop would forbid
vectorisation and report a scalar loop speed; no accumulator at all lets the
optimiser delete the loop and report a number from the realm of fantasy. Both
mistakes were made before this note was written.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

CALIB = Path(__file__).resolve().parent.parent / "results" / "calibration.json"
WORK = Path(__file__).resolve().parent.parent / ".cache" / "build"

PROBE = r"""
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#define N (1<<22)      /* 32 MB: certainly larger than any cache here */
#define REPS 12
static inline double now(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);
  return t.tv_sec*1e9+t.tv_nsec;}
int main(void){
  double *a; long i; int r;
  posix_memalign((void**)&a,64,(size_t)N*8);
  for(i=0;i<N;i++) a[i]=1.0+(double)(i&7)*1e-3;

  double acc=0.0;
  for(r=0;r<2;r++){acc=0.0; for(i=0;i<N;i++) acc+=a[i];}
  double t0=now();
  for(r=0;r<REPS;r++){acc=0.0; for(i=0;i<N;i++) acc+=a[i];}
  double t1=now();
  double read_gbs = ((double)N*8.0*REPS) / ((t1-t0)/1e9) / 1e9;

  printf("%.2f %.6e\n", read_gbs, acc);
  return 0;
}
"""


def calibrate(force: bool = False) -> dict:
    """Measure streaming read bandwidth. Cached between runs.

    Only the read probe survives. A copy probe was tried and thrown away: the
    optimiser deletes every store except the last repetition's, because each
    repetition overwrites the one before it, so the probe reported 335 GB/s on
    hardware that streams at 38. One honest number beats two, one of which lies.
    """
    if CALIB.exists() and not force:
        return json.loads(CALIB.read_text())

    WORK.mkdir(parents=True, exist_ok=True)
    src = WORK / "calib.c"
    exe = WORK / "calib.bin"
    src.write_text(PROBE)
    subprocess.run(
        ["gcc", "-O3", "-march=native", "-o", str(exe), str(src)], check=True
    )
    out = subprocess.run([str(exe)], capture_output=True, text=True, check=True)
    read_gbs, _ = out.stdout.split()
    read_gbs = float(read_gbs)
    if not (0.1 < read_gbs < 2000):
        raise RuntimeError(
            f"calibration probe produced an implausible figure ({read_gbs} GB/s) — "
            "the probe itself is broken"
        )
    payload = {
        "stream_read_gbs": round(read_gbs, 2),
        # A kernel that both reads and writes can exceed the pure-read figure, and
        # the figure is a floor on what the hardware can carry rather than a spec.
        # So the exclusion threshold is deliberately generous: it exists to catch
        # figures that are physically impossible (the observed failure mode was
        # 700 GB/s on this machine), not to police marginal ones.
        "peak_gbs": round(read_gbs * 2.5, 2),
        "probe": "32 MiB array, 12 reps, 2 warm-up reps, vectorisable accumulation",
    }
    CALIB.parent.mkdir(parents=True, exist_ok=True)
    CALIB.write_text(json.dumps(payload, indent=2))
    return payload
