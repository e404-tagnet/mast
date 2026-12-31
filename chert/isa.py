"""Chert — the machine-side representation.

A candidate program is *not* text. It is a set of independent chains of
elementwise operations, plus one tiling integer.

Deliberately absent from the primitives: loops, variables, control flow,
functions, named abstractions. A candidate can only say "read, write,
arithmetic, in what order, in how many independent strands" — which is the whole
of what the hardware offers.

Everything above that is emitted later, and only so the machine will run it.
"""

from __future__ import annotations

from dataclasses import dataclass

# The machine's entire vocabulary. Arity is fixed.
ARITY: dict[str, int] = {
    "add": 2,
    "sub": 2,
    "mul": 2,
    "fma": 3,
    # cross-lane: the two that are not a map. `perm` moves data between lanes,
    # `red` folds a whole tile to one value. Neither can be written as "lane i
    # depends on lane i", and no loop shape expresses them.
    "perm": 1,
    "red": 1,
}

# Butterfly stages of a shuffle network. Every one is tile-invariant: XOR with a
# constant moves data the same way inside a 1024-lane tile as inside a 1M-lane one,
# so the textbook, scheduled and ceiling forms still compute the same answer.
PERMUTATIONS: dict[str, str] = {
    "xor1": "swap adjacent lanes",
    "xor2": "butterfly, stage 2",
    "xor4": "butterfly, stage 4",
}

# Scalars: places a cross-lane fold can land. One value, not a lane-wise array.
SCALARS: tuple[str, ...] = ("s0", "s1")

SYMBOL: dict[str, str] = {
    "add": "+",
    "sub": "-",
    "mul": "*",
}

# Arithmetic weight per operation, for the compute-side physics check.
FLOPS: dict[str, int] = {
    "add": 1, "sub": 1, "mul": 1, "fma": 2, "perm": 0, "red": 1,
}

# Buffer pool. Names are addresses, not meanings. Any resemblance to a variable
# is the reader's bias.
BUFFERS: tuple[str, ...] = ("a", "b", "c", "d", "e", "f", "g", "h")

# The one physical dimension a candidate reasons about directly: how much of the
# working set is touched before moving on. Cache tier, in one integer.
TILES: tuple[int, ...] = (1024, 4096, 16384, 65536, 262144)

# Recipe a human expert would use without searching: fuse everything, keep the
# tile comfortably inside L2, unroll by hand. Column C of the comparison.
CEILING_TILE = 4096
CEILING_UNROLL = 4


@dataclass(frozen=True, slots=True)
class Op:
    """One elementwise operation over every lane of the tile."""

    kind: str
    dst: str
    args: tuple[str, ...]
    param: str = ""

    def __post_init__(self) -> None:
        if self.kind not in ARITY:
            raise ValueError(f"unknown op kind: {self.kind!r}")
        if len(self.args) != ARITY[self.kind]:
            raise ValueError(
                f"{self.kind} takes {ARITY[self.kind]} sources, got {len(self.args)}"
            )
        for name in self.args:
            if name not in BUFFERS:
                raise ValueError(f"unknown buffer: {name!r}")
        if self.kind == "red":
            if self.dst not in SCALARS:
                raise ValueError(f"red must write a scalar, got {self.dst!r}")
        elif self.dst not in BUFFERS:
            raise ValueError(f"unknown buffer: {self.dst!r}")
        if self.kind == "perm" and self.param not in PERMUTATIONS:
            raise ValueError(
                f"perm needs a permutation from {sorted(PERMUTATIONS)}, got {self.param!r}"
            )

    def as_c(self, idx: str, scale: str | None = None) -> str:
        """Elementwise C for lane `idx`.

        `scale` multiplies the first source. It is used to make each operation
        depend on a value that changes every repetition, so nothing can be hoisted
        or recognised as repetition-invariant. All three emitters apply it
        identically, so the three still compute the same answer.
        """
        src = [f"{s}[{idx}]" for s in self.args]
        if scale and src:
            src[0] = f"({src[0]} * {scale})"
        if self.kind == "fma":
            return f"{self.dst}[{idx}] = {src[0]} * {src[1]} + {src[2]};"
        return f"{self.dst}[{idx}] = {src[0]} {SYMBOL[self.kind]} {src[1]};"

    def reads(self) -> tuple[str, ...]:
        # a fold reads its own accumulator: `s += acc` depends on the old value
        return self.args + ((self.dst,) if self.kind == "red" else ())

    def writes(self) -> tuple[str, ...]:
        return (self.dst,)


@dataclass(frozen=True, slots=True)
class Candidate:
    """A complete program: independent chains, one tiling, one width.

    Chains are executed *interleaved, element by element*, inside the tile. That
    interleaving is not a hint bolted on afterwards — it is the reason the
    representation has chains at all.
    """

    width: int
    tile: int
    chains: tuple[tuple[Op, ...], ...]

    def __post_init__(self) -> None:
        if self.width <= 0:
            raise ValueError("width must be positive")
        if self.tile <= 0:
            raise ValueError("tile must be positive")
        if self.tile > self.width:
            raise ValueError("tile exceeds width")
        if self.width % self.tile:
            raise ValueError(
                "tile must divide width exactly: a partial tile would fold a "
                "different set of lanes than the full-width form"
            )
        if not self.chains:
            raise ValueError("a candidate needs at least one chain")
        self._check_independence()
        self._check_live()

    def _check_live(self) -> None:
        """No operation may write a buffer that nothing consumes before rewriting it.

        A dead store is not work. If a candidate contains one, the optimiser
        deletes it, and the measurement then reports the compiler's cleverness
        instead of the schedule's. So the space under test contains only live
        programs, and this rule is what makes the space honest.
        """
        for ci, chain in enumerate(self.chains):
            consumed: dict[str, bool] = {}
            written: set[str] = set()
            for op in chain:
                for src in op.reads():
                    consumed[src] = True
                if op.dst in written and not consumed.get(op.dst, False):
                    raise ValueError(
                        f"chain {ci}: {op.dst} is rewritten before anything consumes it "
                        "(dead store)"
                    )
                written.add(op.dst)
                consumed[op.dst] = False

    def _check_independence(self) -> None:
        """Chains must not depend on each other, or the interleave is a lie."""
        writes = [set().union(*[o.writes() for o in ch]) if ch else set() for ch in self.chains]
        for i, wi in enumerate(writes):
            for j, wj in enumerate(writes):
                if i != j and (wi & wj):
                    raise ValueError(
                        f"chains {i} and {j} both write {sorted(wi & wj)}: not independent"
                    )
        for i, ch in enumerate(self.chains):
            reads = set().union(*[o.reads() for o in ch]) if ch else set()
            for j, wj in enumerate(writes):
                if i != j and (reads & wj):
                    raise ValueError(
                        f"chain {i} reads {sorted(reads & wj)} written by chain {j}: "
                        "not independent"
                    )

    @property
    def ops(self) -> tuple[Op, ...]:
        """All operations, flattened. Order only matters within a chain."""
        return tuple(op for ch in self.chains for op in ch)

    @property
    def touched(self) -> tuple[str, ...]:
        """Buffers this candidate touches, in first-read order. Scalars excluded."""
        seen: list[str] = []
        for op in self.ops:
            for name in (*op.reads(), *op.writes()):
                if name in BUFFERS and name not in seen:
                    seen.append(name)
        return tuple(seen)

    @property
    def scalars(self) -> tuple[str, ...]:
        """Fold accumulators this candidate uses."""
        out: list[str] = []
        for op in self.ops:
            if op.kind == "red" and op.dst not in out:
                out.append(op.dst)
        return tuple(out)

    @property
    def is_pure_map(self) -> bool:
        """True when nothing crosses a lane. Every candidate in the first runs was."""
        return all(op.kind in ("add", "sub", "mul", "fma") for op in self.ops)

    @property
    def working_set_bytes(self) -> int:
        """Bytes live at once, per tile. The only cost fact a candidate holds."""
        return self.tile * 8 * len(self.touched)

    @property
    def n_ops(self) -> int:
        return sum(len(ch) for ch in self.chains)

    def signature(self) -> tuple:
        """Structural identity, used for de-duplication."""
        return (
            self.width,
            self.tile,
            tuple(
                tuple((o.kind, o.dst, o.args, o.param) for o in ch) for ch in self.chains
            ),
        )

    def shape_signature(self) -> tuple:
        """Structure with tiling, width and buffer names removed: the *form*."""
        return tuple(
            tuple((o.kind, len(o.args), o.param) for o in ch) for ch in self.chains
        )

    def flat_signature(self) -> tuple:
        """Form with the chain partition discarded: the raw form stream."""
        return tuple((o.kind, len(o.args), o.param) for o in self.ops)


@dataclass(frozen=True, slots=True)
class Measurement:
    """One candidate, run three ways on real hardware."""

    candidate: Candidate
    textbook_ns: float
    scheduled_ns: float
    ceiling_ns: float

    @property
    def speedup(self) -> float:
        """Scheduled vs textbook: what the representation buys over the default."""
        return self.textbook_ns / self.scheduled_ns if self.scheduled_ns else float("inf")

    @property
    def ceiling_ratio(self) -> float:
        """Scheduled vs hand-tuned. 1.0 means the representation reached the ceiling."""
        return self.ceiling_ns / self.scheduled_ns if self.scheduled_ns else float("inf")

    @property
    def implied_gbs(self) -> float:
        """*Minimum* memory traffic this timing requires, in GB/s.

        Counted as one read or write of each touched buffer — a lower bound, so a
        figure that fails this check is impossible under any implementation. If the
        minimum already exceeds what the machine can stream, the timing is not a
        result; it is a broken measurement wearing a result's clothes.
        """
        if not self.scheduled_ns:
            return float("inf")
        moved = len(self.candidate.touched) * self.candidate.width * 8
        return moved / (self.scheduled_ns / 1e9) / 1e9

    @property
    def implied_gflops(self) -> float:
        """Arithmetic this timing *requires*, in GFLOP/s.

        The mirror of `implied_gbs`. In a compute-bound regime the memory ceiling
        cannot catch a bogus figure, because the figure is nowhere near the memory
        limit; the arithmetic ceiling is what binds.
        """
        if not self.scheduled_ns:
            return float("inf")
        flops = sum(FLOPS.get(o.kind, 1) for o in self.candidate.ops)
        return flops * self.candidate.width / (self.scheduled_ns / 1e9) / 1e9

    def suspect(self, peak_gbs: float) -> bool:
        return self.implied_gbs > peak_gbs

    def suspect_compute(self, peak_gflops: float) -> bool:
        return self.implied_gflops > peak_gflops

    def as_dict(self) -> dict:
        return {
            "width": self.candidate.width,
            "tile": self.candidate.tile,
            "n_ops": self.candidate.n_ops,
            "n_chains": len(self.candidate.chains),
            "chains": [
                [
                    {
                        "kind": o.kind,
                        "dst": o.dst,
                        "args": list(o.args),
                        "param": o.param,
                    }
                    for o in ch
                ]
                for ch in self.candidate.chains
            ],
            "textbook_ns": self.textbook_ns,
            "scheduled_ns": self.scheduled_ns,
            "ceiling_ns": self.ceiling_ns,
            "speedup": self.speedup,
            "ceiling_ratio": self.ceiling_ratio,
        }