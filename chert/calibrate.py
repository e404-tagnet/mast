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
FMA_CALIB = Path(__file__).resolve().parent.parent / "results" / "calibration-fma.json"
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

FMA_PROBE = r"""
#include <stdio.h>
#include <stdlib.h>
#include <math.h>
#include <time.h>
#define N 4096          /* 32 KiB per array: L1/L2-resident, so this is arithmetic */
#define ITER 40000
static inline double now(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);
  return t.tv_sec*1e9+t.tv_nsec;}
int main(void){
  double *a,*b; posix_memalign((void**)&a,64,N*8); posix_memalign((void**)&b,64,N*8);
  for(long i=0;i<N;i++){a[i]=1.0+(double)(i&7)*1e-3; b[i]=0.5;}
  /* eight independent accumulators: measures throughput, not latency */
  double x0=0.1,x1=0.2,x2=0.3,x3=0.4,x4=0.5,x5=0.6,x6=0.7,x7=0.8;
  double t0=now();
  for(int k=0;k<ITER;k++){
    for(long i=0;i<N;i++){
      x0=fma(x0,a[i],b[i]); x1=fma(x1,a[i],b[i]);
      x2=fma(x2,a[i],b[i]); x3=fma(x3,a[i],b[i]);
      x4=fma(x4,a[i],b[i]); x5=fma(x5,a[i],b[i]);
      x6=fma(x6,a[i],b[i]); x7=fma(x7,a[i],b[i]);
    }
  }
  double t1=now();
  double flops = (double)ITER*N*8.0*2.0;
  double gflops = flops/((t1-t0)/1e9)/1e9;
  /* one dependent accumulator: measures latency */
  double y=0.1; t0=now();
  for(int k=0;k<ITER;k++){ for(long i=0;i<N;i++){ y=fma(y,a[i],b[i]); } }
  t1=now();
  double lat = ((double)ITER*N*2.0)/((t1-t0)/1e9)/1e9;
  /* array FMA, the shape a candidate actually compiles to. Independent per lane,
     so this vectorises, and it is the honest ceiling for this workload. */
  double *x; posix_memalign((void**)&x,64,N*8);
  for(long i=0;i<N;i++) x[i]=1.0+(double)(i&7)*1e-4;
  t0=now();
  for(int k=0;k<ITER;k++){ for(long i=0;i<N;i++) x[i]=fma(x[i],a[i],b[i]); }
  t1=now();
  double arr = ((double)ITER*N*2.0)/((t1-t0)/1e9)/1e9;

  /* every accumulator must be consumed or the optimiser deletes the loops that
     computed them, and the probe reports a fantasy figure */
  printf("%.2f %.2f %.2f %.6e\n", gflops, lat, arr,
         x0+x1+x2+x3+x4+x5+x6+x7+x[0]+y);
  return 0;
}
"""


def fma_ceiling(force: bool = False) -> dict:
    """Measure the machine's fused-multiply-add throughput and latency.

    The arithmetic counterpart of the bandwidth probe. Eight independent
    accumulators give throughput; one dependent accumulator gives latency. The gap
    between the two numbers is the entire reason the arrangement experiment exists:
    a dependency chain can only ever run at latency, and independent strands are
    what let the machine run at throughput.
    """
    if FMA_CALIB.exists() and not force:
        return json.loads(FMA_CALIB.read_text())

    WORK.mkdir(parents=True, exist_ok=True)
    src = WORK / "fma.c"
    exe = WORK / "fma.bin"
    src.write_text(FMA_PROBE)
    subprocess.run(["gcc", "-O3", "-march=native", "-o", str(exe), str(src),
                    "-lm"], check=True)
    out = subprocess.run([str(exe)], capture_output=True, text=True, check=True)
    throughput, latency, array, _ = out.stdout.split()
    throughput, latency, array = float(throughput), float(latency), float(array)
    for name, value in (("throughput", throughput), ("latency", latency), ("array", array)):
        if not (0.1 < value < 5000):
            raise RuntimeError(f"FMA probe implausible for {name}: {value} GFLOP/s")
    payload = {
        "fma_throughput_gflops": round(throughput, 2),
        "fma_latency_gflops": round(latency, 2),
        "array_fma_gflops": round(array, 2),
        "latency_over_throughput": round(latency / throughput, 3),
        # The array form is what a candidate actually compiles to: independent per
        # lane, so it vectorises. An eight-register loop is a different measurement
        # and came out *lower* than a vectorised array loop, so it cannot be used as
        # the ceiling. Take the best of the two and add a margin.
        "peak_gflops": round(max(throughput, array) * 1.3, 2),
        "probe": "4096-element L1-resident arrays, 40000 iterations; "
                 "8 independent accumulators, 1 dependent accumulator, and a "
                 "vectorisable array FMA",
    }
    FMA_CALIB.write_text(json.dumps(payload, indent=2))
    return payload