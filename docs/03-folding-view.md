# 03 — The folding view: is there a native form?

Machine: `ag2i`, Ryzen 7 7840HS, 16 MiB L3, streaming read 33.5 GB/s. Buffers
64 MiB each, so no buffer or pair of buffers can be resident between repetitions.
Churn on throughout. 5 problems x 12 blind candidates x 2 seeds per problem.

## What was added

**Two primitives that are not a map.** `perm` moves data *between* lanes
(butterfly shuffle: `dst[i] = src[i ^ k]`). `red` folds a whole tile to one
scalar — the only operation in the space where a value crosses every lane.
Neither can be written as "lane i depends on lane i", and neither is expressible
as a loop over lanes.

**A different measurement.** The old KPI asked whether structure looked like a
map. The new one catalogues the idioms a person would actually recognise —
*map*, *map→fold*, *fold→map*, *shuffle→map*, *map→shuffle*, *shuffle→map→fold* —
and reports the **fraction of recurring structure that matches one**. Lower is
better. 1.00 means the search found nothing a person could not have written.

**The folding questions** (`chert/landscape.py`), borrowed from protein folding:

- *basin stability* — do independent starting points relax to the same shape?
- *degeneracy* — how many **different** shapes reach the same cost?
- *ruggedness* — how much does cost move when the shape moves by one operation?

## Result

| problem | ops | median speedup | idiom distance | degeneracy | ruggedness |
|---|---|---:|---:|---:|---:|
| narrow-3buf | 3 | 2.64x | **1.00** | 0.50 | **0.00** |
| mid-6buf | 3 | 1.73x | **1.00** | 0.38 | **0.00** |
| fold-tail | 3 | 1.61x | **1.00** | 0.40 | **0.00** |
| shuffle-map | 3 | 1.87x | **1.00** | 0.27 | **0.00** |
| wide-8buf | 5 | 1.88x | **1.00** | 0.60 | **0.00** |

Nothing was flagged by the physics check. The ~2x result from
`02-second-measurement.md` survives at a width where cache residency is
impossible, which is the first time it has been measured without that suspicion.

## What the folding view says, and it is not good news

**Ruggedness 0.00.** Change one operation and the cost does not move. Every point
in the neighbourhood of a good shape is equally good. That is a flat valley, not a
funnel.

**Degeneracy 0.27–0.60.** Between a quarter and three fifths of the near-best
candidates are *structurally different* from each other. There is no unique
native fold. The machine does not have a preferred arrangement; it has a
preferred *throughput*, and many shapes deliver it.

**Idiom distance 1.00, on every problem, including the two built to demand
cross-lane work.** The new primitives are used — `map→fold` and `shuffle→map`
both appear in the motifs — but every shape that appears is still one a person
would write, in the order a person would write it. The search never had to invent
a form.

## The conclusion this supports

Everything measured here is **memory-bound**. When the bottleneck is memory, the
cost of an arrangement is set almost entirely by how many bytes it touches, not
how they are arranged — so all arrangements that touch the same bytes cost the
same, and the landscape is flat by construction.

A flat landscape has no fold. Which means:

> At the level of these primitives on this machine, there is no "natural" form to
> discover. The machine's native answer is one rule — touch memory as little as
> possible — and one rule is not a language.

That is a real result, and it is a negative one. It also predicts where a funnel
*would* appear: in a regime where the machine discriminates between arrangements,
i.e. **compute-bound** work, where arithmetic intensity, instruction mix, register
pressure and shuffle throughput actually differ between shapes. That is the next
experiment, and it needs a different corpus: dense arithmetic over data that fits
in cache, not streaming over data that does not.

## Method note

The first attempt at this experiment used 8 MiB buffers and produced nonsense: a
textbook loop reporting 0.16 ms for 72 MB of traffic (450 GB/s on a 33 GB/s
machine). Churn stopped the compiler hoisting the work but could not stop the
*data* from sitting in L3 between repetitions, so the variant that happened to
enjoy residency looked several times faster. **Churn is necessary but not
sufficient: the working set must also exceed last-level cache.** Buffers are now
64 MiB by default so that this cannot recur silently.
