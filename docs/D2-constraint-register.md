# D2 — Constraint register

Deliverable D2 from the original PID, done properly: every human assumption this
programme inherits, stated out loud, with whether it can be designed away.

The useful form of *systemising* — stripping inherited assumption down to what
the machine actually is — is not a new kernel. It is this list.

| # | Assumption inherited | Layer | Can it be removed? |
|---|---|---|---|
| 1 | Two-state logic is the substrate | Physics | No. Transistors are on or off. Not a design choice. |
| 2 | Bit-pattern *meanings* — two's complement, IEEE-754, character codes | Encoding | Convention, replaceable in principle, pointless in practice. Fixed for this programme. |
| 3 | The instruction set exists: fixed-width ops, registers, memory addresses | Hardware | No, on this machine. Yes in simulation, at the cost of realism. |
| 4 | Sequential issuance with out-of-order finishing | Hardware | No. |
| 5 | Caches, prefetch, and memory hierarchy decide speed | Hardware | No — and this is the one physical fact the representation is built around. |
| 6 | Floating-point arithmetic with a rounding mode | Numerics | Partly. Integers are another study. |
| 7 | A program is a text file on a filesystem | Toolchain | Yes, and we do remove it: candidates are graphs, not files. |
| 8 | A compiler sits between intent and execution | Toolchain | Not removed — deliberately kept, because the compiler is the opponent being measured. |
| 9 | Loops, because memory must be walked by a counter | Representation | **Removed.** No loop primitive exists. The loop is emitted, not expressed. |
| 10 | Variables and names | Representation | **Removed.** Buffers are addresses. |
| 11 | Control flow | Representation | **Removed.** A candidate is straight-line. |
| 12 | Functions and abstraction | Representation | **Removed.** |
| 13 | Base-10 thinking | Representation | Absent. Nothing counts in tens here. |
| 14 | Elementwise operations over flat arrays | Representation | **Present, and load-bearing.** This is the biggest remaining bias. It exists because it is what can be measured honestly today. Recorded as a known limit, not hidden. |
| 15 | Wall-clock time as the objective | Measurement | Chosen, not inherited. Energy per operation is the alternative and is not yet instrumented. |
| 16 | A human reads the output and decides what is interesting | Judgement | Cannot be removed. Can be *blinded*: no inspection mid-run, fitness is mechanical, two independent seeds. |
| 17 | The benchmark set | Judgement | Cannot be removed, only diversified. A narrow set produces a language with one sentence in it. |
| 18 | The designer is human | Everything | Cannot be removed. The goal is minimising anthropocentric bias, not eliminating the designer. |

## Standing rule

Any new primitive added to the vocabulary must be justified as *a fact about the
machine*, never as *a convenience for expressing a result*. The second kind is how
the bias gets back in, and it will always feel reasonable at the time.
