<!-- TAGNET README HEADER — Catppuccin Mocha — do not edit by hand -->
<div align="center">

[![License](https://img.shields.io/github/license/e404-tagnet/mast?color=313244&labelColor=11111b&label=License&style=flat-square)](https://github.com/e404-tagnet/mast/blob/main/LICENSE)
[![Status](https://img.shields.io/badge/Status-instrument%20stage-f9e2af?labelColor=11111b&style=flat-square)](https://github.com/e404-tagnet/mast/pulse)
[![Version](https://img.shields.io/github/v/release/e404-tagnet/mast?color=313244&labelColor=11111b&label=Version&style=flat-square)](https://github.com/e404-tagnet/mast/releases)
[![Repo](https://img.shields.io/badge/Repo-mast-94e2d5?labelColor=11111b&style=flat-square&logo=github&logoColor=94e2d5)](https://github.com/e404-tagnet/mast)
[![Tagnet](https://img.shields.io/badge/By-Tagnet-89dceb?labelColor=11111b&style=flat-square&logo=tag&logoColor=89dceb)](https://tagnet.dev)

</div>
<!-- TAGNET README HEADER — end -->

# MaST — Machina Strata

> A language machine-built, not machine-shaped.

**Status: instrument stage, first honest number.** Nothing here claims to be a
language yet. What exists is a measuring instrument, a blind search over a
machine-side program representation, and one result that survived its own
errors: an explicit schedule beats ordinary source code by about **2x** and ties
a competent hand-written loop, no better. Read
[`docs/02-second-measurement.md`](./docs/02-second-measurement.md) before
believing any figure here — it records five ways the instrument lied first.

This repository was previously `radix-n-system`, and the imagined language was
called AXON. Both names are retired. The original framing decks are kept in
[`docs/archive/`](./docs/archive) as provenance — they record what was believed
before anything was measured.

- **MaST** — the programme: instruments, measurements, findings.
- **Chert** — the representation, and any language that emerges from it. Named
  for the stone shaped by *knapping*: reduction, not addition. You strike
  material away and the form appears. That is the method.

## The claim

Not "a new programming language". One falsifiable sentence:

> A program expressed as an explicit schedule — operations, dependency order,
> working-set size — reaches performance ordinary source code cannot, because a
> compiler will not reorder across the constraints a human wrote down.

If that is false, the programme is empty. That is the point of stating it this
way. Current answer: it is true, by roughly 2x, and no better than a human — and the
folding analysis in [`docs/03-folding-view.md`](./docs/03-folding-view.md) and
[`docs/04-compute-regime.md`](./docs/04-compute-regime.md) says why: in both a
memory-bound and a compute-bound regime the cost landscape is flat, so there is no
native fold, and no shape appears that a person would not have written. Arrangement
is not yet a lever on this hardware.

## Death condition

Written before the first measurement, dated, not renegotiated afterwards:

> If the best schedule found in the machine-side representation fails to beat the
> equivalent textbook C by 10% on measured wall time, the representation adds
> nothing and Chert is abandoned.

A project that cannot fail cannot teach anything.

## What is actually built

| Component | File | What it does |
|---|---|---|
| Vocabulary | `chert/isa.py` | The machine's op set: `add`, `sub`, `mul`, `fma`. No loops, no variables, no control flow, no functions. |
| Bridge | `chert/emit.py` | Candidate → C. Two emitters — textbook and tiled — compiled into one binary, timed under identical conditions. |
| Stopwatch | `chert/runner.py` | Real compiler, real hardware, median of repeated runs. Never a simulated cost model. |
| Blind generator | `chert/gen.py` | Random schedules. Deliberately stupid: a clever mutation operator is a human opinion with a keyboard. |
| The eye | `chert/eye.py` | Candidate → dependency diagram, as SVG. You cannot steer what you cannot see. |
| Site plan | `chert/terrain.py` | Population → scatter plot. The search landscape, drawn. |

## Use

```bash
python3 -m chert eye                 # draw the textbook schedule
python3 -m chert grid --ops 10       # sweep tiling over one fixed schedule
python3 -m chert rung1 --churn        # the comparison, the honest way
python3 -m chert calibrate           # this machine's streaming bandwidth
```

Requires `gcc`. Writes `.cache/build/` (compiled candidates) and `results/`.

## Instrument rules

Not style preferences. Each exists because breaking it turns a measurement back
into an opinion.

1. Write the fitness function before the search.
2. Never look at candidates mid-run. Log only, look at the end.
3. Keep the losers. Near-misses are the data; delete them and you cannot tell a
   found structure from a lucky stumble.
4. Run twice from different seeds. Convergence is signal; divergence measures
   your own bias.
5. Never simulate the score. Simulate the space if it is cheaper — never the judge.
6. Never name a pattern by its human function. Call a shape by its shape.
7. Never add a primitive because a result was awkward to express. That is
   guidance, not discovery.
8. **Run every benchmark twice: once plain, once with `--churn`.** Churn makes
   every operand change each repetition. A result that only exists in the plain
   run is a cache measurement, not a schedule measurement — this is how a "7x"
   turned out to be a "2x" (see `docs/02-second-measurement.md`).
9. Exclude anything the physics check flags. An implied bandwidth above the
   machine's own calibrated ceiling is a broken measurement, not a fast schedule.

## Provenance: what already lost

The premise that the machine's own structure should be primary has been tried.
Knowing where it died is cheaper than repeating it.

- **Lisp machines** — vertical integration bought unmatched productivity, then
  the entire stack went obsolete on one day. The "machine-natural" form it
  encoded was the Lisp bias, renamed.
- **Forth chips** — minimalism is real, but the stack exists to make a tiny
  compiler possible. It is not a mirror of the CPU.
- **Connection Machine** — parallelism taken seriously, then beaten on
  price-performance by commodity clusters.
- **Transputer** — concurrency cast in silicon. A feature in hardware cannot be
  revised, and the line was sold off.
- **Itanium / EPIC** — *the closest precedent.* Its thesis was "move the
  intelligence into the compiler, keep the hardware simple". It shipped at
  enormous cost and lost, because a compiler cannot know at compile time what
  will be resident at run time. Any claim made here must explain why it is not
  Itanium again.
- **APL / J** — terseness is a human aesthetic optimisation, not a machine one.

The pattern: **every removed bias is replaced by another bias.** The goal is not
purity. It is to *measure* how much human assumption is still load-bearing.

## Licence

GPL-3.0. See [`LICENSE`](./LICENSE).

<!-- TAGNET README FOOTER — start -->

<div align="center">

**Like this work? Fuel the next widget / experiment / scaffold.**

[![Buy Me a Coffee](https://img.shields.io/badge/Buy%20Me%20a%20Coffee-%23FFDD00?style=for-the-badge&logo=buy-me-a-coffee&logoColor=black)](https://buymeacoffee.com/tagnet.net)
[![Patreon](https://img.shields.io/badge/Support-Patreon-ff424d?logo=patreon&logoColor=white&style=for-the-badge)](https://www.patreon.com/VeritasExMachina?utm_campaign=creatorshare_creator)

<small>Crafted with caffeine, curiosity, and a Catppuccin palette · © e404-tagnet</small>

</div>
<!-- TAGNET README FOOTER — end -->