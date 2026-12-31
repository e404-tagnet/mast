# MaST — programme plan

Machina Strata. Three rungs, each gated on the one before. Nothing on a rung
starts until the rung below has produced a number.

## Rung 1 — does the representation buy anything? (one weekend)

The only question that matters right now.

Three dishes, three ways:

| | What it is | Why |
|---|---|---|
| **A — textbook** | Ordinary C, written the way a person naturally writes it. Full passes, one loop per operation. `gcc -O3 -march=native`. | The baseline. This is the honest opponent. |
| **B — scheduled** | The same operations, expressed as an explicit schedule: dependency order plus working-set size. | The thing under test. Produced by blind sampling, not by hand. |
| **C — hand-tuned** | Same maths, tuned by a human expert. | The ceiling. If B approaches C, the representation is doing real work. |

Verdict rule, written before running:

- **B ≥ 0.9 × C** → the representation has legs; continue to rung 2.
- **B ≈ A** (no gain over textbook) → the representation adds nothing. Stop.

Measurements: median of ≥ 9 process launches, ≥ 20 kernel repetitions each.
Wall time. Optionally energy per operation via `perf stat -e power/energy-pkg/`.
Report median and interquartile range, never the best run.

## Rung 2 — is the discovered structure a language? (weeks)

Only if rung 1 shows a gain.

1. Sample a wide corpus. Many *different* problems, not one benchmark repeated —
   or the emergent "language" will be able to say exactly one sentence.
2. Extract recurring sub-graphs. Not by hand: cluster the assemblage and let the
   repeats show themselves.
3. Name them last. Never by human function — calling a shape a "loop" or a "map"
   re-imports the entire bias at the final step, silently.
4. Build the bridge. An executor and a diagram reader for the named types only.
   Never a syntax.

The output of rung 2 is a *catalogue*, like a lithic typology: this is the form
that recurred, this is how often, this is what it costs. Not a grammar.

## Rung 3 — anything physical

Not planned. Almost certainly never necessary. The bias under investigation lives
at the representation layer, not the operating-system layer, and every historical
attempt to escape bias by building a machine produced a different bias at
enormous cost. See `README.md` provenance.

## What is deliberately not being built

- A kernel. Falsifies nothing about the claim; maximises human authorship per line.
- A compiler from scratch. Falsifies nothing; a human writes a human-shaped compiler.
- A build system. Not a research question.
- A syntax. Syntax is the last layer and the least load-bearing.

## The irreducible residue

Choosing the space and the cost model is a human act. That is not avoidable and
should not be hidden. The distinction that matters: those are choices about **the
problem**, not about the answer. You cannot avoid choosing the game. You can
avoid choosing the winner.

Evolution specified "survive in this niche" and produced eyes. Nobody specified
eyes.
