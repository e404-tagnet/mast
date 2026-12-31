# 04 — Compute-bound regime: does the machine prefer any arrangement?

Machine: `ag2i`, Ryzen 7 7840HS. Buffers 256 KiB each (L2-resident), 32 in-place
fused multiply-adds over 4 accumulators, churn on. 2026-12-31.

## The question

`03-folding-view.md` found a flat landscape and blamed it on memory: when the
bottleneck is fetching, cost is set by bytes touched, not by arrangement. That
predicted where a fold *should* appear — compute-bound work, where arithmetic
intensity and instruction mix differ between shapes.

So: hold the work **exactly fixed** and vary only the arrangement. Same 32
operations, same buffers, same width, same tiling. Only the partition into
independent strands changes, plus one variant with a different *order* but still
one strand, to separate "different order" from "stated independence".

## Death condition, written before the run

> If the fastest arrangement is not at least 15% faster than the slowest,
> arrangement does not matter even in a compute-bound regime, and there is no
> native form to find in this vocabulary. The programme then has no claim left to
> test at this level and stops there.

## Result

| strands | operations | time | vs 1 strand | GFLOP/s |
|---:|---:|---:|---:|---:|
| 1 (grouped) | 32 | 0.054 ms | 1.00x | 38.5 |
| 1 (interleaved order) | 32 | 0.054 ms | 1.00x | 38.6 |
| 2 | 32 | 0.055 ms | 0.99x | 38.0 |
| 4 | 32 | 0.054 ms | 1.01x | 38.7 |

**Spread 1.02x. Threshold 1.15x. Verdict: arrangement does not matter.**

## The result that nearly got published as its opposite

The first pass reported a spread of **1.22x** and printed `arrangement MATTERS`.
The second pass on identical settings reported **1.01x** and printed `DOES NOT
MATTER`.

Nothing had changed. The 1.22x was noise. Per-variant run-to-run spread across
three passes reached **14.3%** on the worst variant (median 0.8%), which is larger
than the effect being claimed.

The command now repeats the whole set and refuses to give a verdict when its own
noise exceeds the effect: it prints `INCONCLUSIVE` instead. That gate fired on the
first attempt at this experiment, which is the only reason the 1.22x is not in the
README as a finding.

## Why arrangement cannot matter here

The kernel reaches **~38 GFLOP/s**, which is about 8 flops per cycle — two
vector fused multiply-adds per cycle. That is the hardware's vector arithmetic
limit. It gets there with **one strand**, because the compiler vectorises across
lanes: 32 768 independently-computed elements already supply far more parallel
work than a four-wide FMA unit can consume. Declaring four strands adds nothing
that SIMD has not already extracted.

So the machine's preference in this regime is not a shape. It is a property:
**be vectorisable.** Which, like "touch memory less", is one rule — and one rule
is not a language.

## The physics check is not trustworthy in this regime yet — recorded, not hidden

The arithmetic ceiling probe reports three different numbers:
register-loop 19.25 GFLOP/s, array FMA 2.44 GFLOP/s, and candidates at 38.5
GFLOP/s. The candidate figure is consistent with the hardware's vector peak; the
probes are too low, because their loop shapes do not vectorise the way the
emitted kernel does.

Consequence: the compute-side physics check currently flags healthy measurements
as impossible (1.5x "of peak"). It is therefore **not being used to exclude
anything**. It is printed, and this note is the reason its flags can be ignored.
Fixing it needs a probe that compiles to the same code shape as the thing it is
calibrating — which is the same trap as the bandwidth probe, in a new place.

## Where the programme now stands

Two regimes tested, both flat:

| regime | bottleneck | landscape | native form found |
|---|---|---|---|
| memory-bound (streaming, 64 MiB buffers) | bandwidth | flat: ruggedness 0.00 | no |
| compute-bound (L2-resident, 32 ops/element) | vector arithmetic | flat: spread 1.02x | no |

Two different mechanisms, one conclusion. In the memory regime cost is set by
bytes touched; in the compute regime by vector width. Neither leaves room for the
arrangement of operations to matter, and in neither did a shape appear that a
person would not have written.

The claim in the README therefore survives only in its weakest form: **an explicit
schedule beats an ordinary implementation by about 2x, and ties a competent human
by 1.00x.** There is no evidence of a native form in this vocabulary.

## What would have to be true for a fold to exist

The vocabulary would need to expose something a compiler cannot already extract
from an ordinary loop. Two candidates remain, and neither is cheap:

1. **Lane count and register pressure as first-class choices.** Let the schedule
   choose how many lanes a value occupies and how many live values are in flight
   — the one resource a portable compiler cannot trade freely.
2. **Cross-lane topology.** Not just "shuffle", but *which* network and how many
   stages, so the schedule can choose a topology the compiler would not.

If neither produces a non-flat landscape, the honest conclusion is that
machine-native arrangement is not a lever on this class of hardware, and the
programme should be reported as a negative result rather than continued.
