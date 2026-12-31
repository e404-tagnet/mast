# 01 — First measurement, and what it does and does not mean

Run on `ag2i` (AMD Ryzen 7 7840HS), Fedora 45, `gcc 16.2.1 -O3 -march=native
-ffp-contract=fast`. 2026-12-30.

## Setup

One fixed 10-operation schedule, expressed in two ways and compiled into **one
binary**, timed under identical conditions:

- **textbook** — one complete pass over the array per operation, full width.
- **scheduled** — the same operations applied tile-at-a-time, so the working set
  stays inside cache.

Same arithmetic, same operation order, same compiler flags. The only variable is
how much data is touched before moving on — which in the representation is a
single integer, and in ordinary source code is invisible.

Buffer width 1M doubles (8 MiB each), so nothing fits in cache on its own.

## Result 1 — tile sweep, one schedule

| tile | working set | scheduled vs textbook |
|---:|---:|---:|
| 1 024 | 64 KiB | 1.87× |
| 4 096 | 256 KiB | 1.87× |
| 16 384 | 1 MiB | 1.84× |
| 65 536 | 4 MiB | 1.87× |
| 262 144 | 16 MiB | 1.39× |
| 1 048 576 | 64 MiB | 1.02× |

A single integer swings performance by 1.83×. At full width the arrangement is
indistinguishable from the textbook version, which is the expected sanity check:
the scheduled form degenerates to the textbook form when the tile is the width.

## Result 2 — blind sample, 24 candidates, seed 1

| | value |
|---|---|
| speedup range | 1.22× – 2.52× |
| median | 1.74× |
| fastest | 2.52× at tile 1 024 |
| slowest | 1.22× at tile 262 144 |

Every one of 24 randomly generated candidates beat the textbook version. Grouped
by tiling, the pattern is consistent: small working sets win, 16 MiB loses about a
third of the gain.

`results/sample-1.json` holds every candidate together with its operations — the
assemblage, kept whole.

## What this does **not** mean

This is not evidence for the claim. It reproduces a known effect: fusing passes so
the working set stays resident. Any competent performance engineer knows this and
would write the fused version by hand.

So the honest reading:

- **The instrument works.** It compiles, executes, measures, and draws. Numbers are
  stable across runs and physically coherent — the cliff appears exactly where the
  working set exceeds the last-level cache.
- **The representation is not yet earning its keep.** The winning search space is
  currently one integer. A human given that integer would do as well.
- **The death condition is not triggered, and not satisfied either.** It asks
  whether a *found* schedule beats textbook C. Trivially yes here. The real
  question — whether blind search finds structure a human would not have thought
  to write — is untouched by this run.

## What the next run must change

1. **Widen the space.** One integer is not a language. Operation order, buffer
   reuse, chains that run independently, and redundant work all need to be in the
   space before "found structure" means anything.
2. **Add the hand-tuned ceiling.** Without column C there is no way to tell whether
   a found schedule is good or merely better than bad.
3. **Two seeds, compared.** Convergence between independent lineages is the only
   evidence that a recurring structure is real rather than an artefact of one
   generator.
4. **A wider corpus.** One problem shape produces a language with one sentence in
   it.
5. **Count the bias.** Fraction of recurring structures that map onto human
   concepts. This is the number the whole programme is ultimately about, and it is
   currently unmeasured.
