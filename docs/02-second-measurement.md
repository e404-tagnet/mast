# 02 — Second measurement: five ways the instrument lied, and the number that survived

Machine: `ag2i`, AMD Ryzen 7 7840HS, Fedora 45, `gcc 16.2.1 -O3 -march=native
-ffp-contract=fast`. Streaming read bandwidth measured by the harness itself:
**33.5 GB/s**. 2026-12-31.

## The shape of this document

The first measurement (`01-first-measurement.md`) is kept as written, including
the claim that tiling alone buys 1.83x. **That claim was wrong.** It was an
instrument error, and this document records how it was found and what replaced it.

Five separate faults were found in the measuring apparatus. Every one of them
produced confident, stable, reproducible, wrong numbers. None was a fault in the
idea being tested.

## Fault 1 — dead stores deleted

Random candidates rewrote buffers that nothing consumed. The optimiser removed
those stores, so the scheduled form did less work than the textbook form.
A "23x speedup" was measured this way.

*Fix:* a liveness rule in the representation. No buffer may be rewritten before
something consumes its current value. A dead store is not a program.

## Fault 2 — page-offset aliasing

All buffers were page-aligned identically, so their addresses agreed in the low
12 bits. Load-store forwarding stalled in bursts. The same binary flipped between
two stable states **2.7x apart** between runs.

*Fix:* each buffer is offset by a different multiple of 512 bytes, still 64-byte
aligned. Repeatability became exact (0.45 / 0.45 / 0.45 ms).

## Fault 3 — cold start averaged into the mean

The first repetition paid every cold miss. With a working set larger than
last-level cache, that cost dominated. The same binary reported per-repetition
times differing by 4x depending on how many repetitions were averaged.

*Fix:* an untimed warm-up pass before the clock starts.

## Fault 4 — the build cache ignored the build parameters

Binaries were keyed on the candidate alone, but the repetition count is compiled
into the source. A binary built for one repetition count was silently reused for
another, and the result divided by the wrong divisor.

*Fix:* the key covers every parameter that reaches the emitted source.

## Fault 5 — repetition-invariance, the one that mattered

Even with faults 1–4 fixed, one configuration reported **0.08 ms** for a kernel
that must move 56 MB: an implied **700 GB/s** on a machine that streams at
33 GB/s. Three checks were run:

- the checksums of all three variants agreed exactly — it computed the right answer;
- an instrumented counter confirmed *all* 31,457,280 element-iterations executed;
- the figure was reproducible to the digit.

The work happened and the answer was right. The measurement was still wrong,
because the input buffers were never modified by the kernel, so across
repetitions they were unchanged, and unchanged data does not have to travel from
memory. The kernel was not being measured; the cache was.

*Fix, and the actual experiment:* a **churn** switch. Each operation's first
source is multiplied by a value that changes every repetition
(`churn = 1.0 + (double)r * 1e-12`). Nothing is then repetition-invariant,
nothing can be hoisted, and no input stream can be recognised as unchanged. All
three variants apply the same churn, so the answers still agree.

## The before and after

One fixed 5-operation schedule, `wide-8buf`, same binary layout, churn off vs on:

| tile | working set | scheduled, no churn | scheduled, churn | vs book | vs ceiling |
|---:|---:|---:|---:|---:|---:|
| 1 024 | 56 KiB | 0.55 ms (7.41x) | 2.13 ms | 1.99x | 0.99 |
| 4 096 | 224 KiB | 0.56 ms (7.19x) | 2.15 ms | 1.98x | 0.99 |
| 16 384 | 896 KiB | 0.64 ms (6.48x) | 2.10 ms | 2.01x | 1.04 |
| 65 536 | 3.5 MiB | 0.70 ms (6.10x) | 2.18 ms | 2.01x | 0.97 |
| 262 144 | 14 MiB | 1.52 ms (2.76x) | 2.12 ms | 1.97x | 1.00 |

Two things change at once. The spectacular numbers collapse to **~2x**, and
**the tiling stops mattering** — 2.10 to 2.18 ms across a 250-fold range of tile
size.

That second point is the important one. The earlier finding that "one integer
swings performance by 1.83x" was the cache effect, not the schedule. At
2.13 ms for ~56 MB of compulsory traffic the kernel is running at roughly
26 GB/s, which is essentially the machine's measured streaming bandwidth. It is
bandwidth-bound. Tiling cannot help a kernel that is already saturating memory.

## The surviving result

96 blind candidates (3 problems x 16 x 2 seeds), churn on, physics check on,
8 candidates excluded as physically impossible:

| problem | operations | median speedup | best | vs hand-tuned ceiling |
|---|---|---:|---:|---:|
| narrow-3buf | 3 | **2.50x** | 2.98x | 1.01 |
| mid-6buf | 3 | **1.67x** | 2.03x | 1.01 |
| wide-8buf | 5 | **1.94x** | 2.10x | 0.99 |

**Convergence:** 1.00, 0.50, 1.00 Jaccard between independent seeds.

**Bias KPI: 1.00.** Every recurring motif is a sequence of elementwise
operations over flat buffers — that is, the human concept *map*, wearing whatever
arrangement. The representation can express exactly one concept. That number is
the honest measure of how far this is from machine-native, and it is currently
the whole distance.

## What the results actually say

1. **The claim survives, weakly.** A program expressed as an explicit schedule
   does beat ordinary source code — by about **2x**, consistently, on every
   problem and every seed. The mechanism is fusion: one pass over memory instead
   of one pass per operation.
2. **It does not beat a competent human.** The ceiling ratio is 0.99–1.01. The
   search lands exactly where a person writing one fused loop with a
   rule-of-thumb tile lands. Nothing here is beyond human reach.
3. **The search space is nearly empty here.** With memory saturated, tile choice
   is irrelevant and chain count is irrelevant. The variance that is left is
   mostly the amount of work each candidate does, not how cleverly it is arranged.
4. **One concept is not a language.** KPI 1.00 says the vocabulary is still
   "elementwise arithmetic over flat arrays". Before anything can be called
   machine-native, the space has to contain something that cannot be described
   as a map.

## The standing rule this adds

> Every benchmark must be run twice: once plain, once with churn on. A result
> that only exists in the plain run is a cache measurement, not a schedule
> measurement.

That rule would have caught fault 5 before any figure was published. It is now
the harness's job to enforce it, and it is written into the README so that the
next person cannot skip it either.
