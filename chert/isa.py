"""Chert — the machine-side representation.

A candidate program is *not* text. It is a tiled straight-line schedule over
fixed-width flat buffers: a list of operations plus one tiling integer.

Deliberately absent from the primitives: loops, variables, names with meaning,
control flow, functions. A candidate can only say "read, write, arithmetic,
and in what order" — which is the whole of what the hardware actually offers.

Everything above that (loops, indices, nesting) is emitted later, and only so
the machine will run it.
"""

from __future__ import annotations

from dataclasses import dataclass

# The machine's entire vocabulary. Arity is fixed; nothing takes a variable
# number of arguments, because variable argument counts are a human convenience.
ARITY: dict[str, int] = {
    "add": 2,
    "sub": 2,
    "mul": 2,
    "fma": 3,
}

SYMBOL: dict[str, str] = {
    "add": "+",
    "sub": "-",
    "mul": "*",
}

# Buffer pool. Names are addresses, not meanings. Any resemblance to a
# variable is the reader's bias.
BUFFERS: tuple[str, ...] = ("a", "b", "c", "d", "e", "f", "g", "h")

# The one physical dimension a candidate is allowed to reason about: how much
# of the working set is touched before moving on. Cache tier, in one integer.
TILES: tuple[int, ...] = (1024, 4096, 16384, 65536, 262144)


@dataclass(frozen=True, slots=True)
class Op:
    """One elementwise operation over every lane of the tile."""

    kind: str
    dst: str
    args: tuple[str, ...]

    def __post_init__(self) -> None:
        if self.kind not in ARITY:
            raise ValueError(f"unknown op kind: {self.kind!r}")
        if len(self.args) != ARITY[self.kind]:
            raise ValueError(
                f"{self.kind} takes {ARITY[self.kind]} sources, got {len(self.args)}"
            )
        for name in (self.dst, *self.args):
            if name not in BUFFERS:
                raise ValueError(f"unknown buffer: {name!r}")

    def as_c(self, idx: str) -> str:
        """Elementwise C for lane `idx`."""
        src = [f"{s}[{idx}]" for s in self.args]
        if self.kind == "fma":
            return f"{self.dst}[{idx}] = {src[0]} * {src[1]} + {src[2]};"
        return f"{self.dst}[{idx}] = {src[0]} {SYMBOL[self.kind]} {src[1]};"

    def reads(self) -> tuple[str, ...]:
        return self.args

    def writes(self) -> tuple[str, ...]:
        return (self.dst,)


@dataclass(frozen=True, slots=True)
class Candidate:
    """A complete program in the machine-side representation."""

    width: int
    tile: int
    ops: tuple[Op, ...]

    def __post_init__(self) -> None:
        if self.width <= 0:
            raise ValueError("width must be positive")
        if self.tile <= 0:
            raise ValueError("tile must be positive")
        if self.tile > self.width:
            raise ValueError("tile exceeds width")

    @property
    def touched(self) -> tuple[str, ...]:
        """Buffers this candidate touches, in first-read order."""
        seen: list[str] = []
        for op in self.ops:
            for name in (*op.reads(), *op.writes()):
                if name not in seen:
                    seen.append(name)
        return tuple(seen)

    @property
    def working_set_bytes(self) -> int:
        """Bytes live at once, per tile. The only cost fact a candidate knows."""
        return self.tile * 8 * len(self.touched)

    def signature(self) -> tuple:
        """Structural identity, used for distance and for de-duplication."""
        return (self.width, self.tile, tuple((o.kind, o.dst, o.args) for o in self.ops))

    def shape_signature(self) -> tuple:
        """Structure with the tiling and widths removed: the *form* only."""
        return tuple((o.kind, len(o.args)) for o in self.ops)


@dataclass(frozen=True, slots=True)
class Measurement:
    """One run of one candidate on real hardware."""

    candidate: Candidate
    textbook_ns: float
    tiled_ns: float
    speedup: float
    checksum: float

    def as_dict(self) -> dict:
        return {
            "width": self.candidate.width,
            "tile": self.candidate.tile,
            "n_ops": len(self.candidate.ops),
            "ops": [
                {"kind": o.kind, "dst": o.dst, "args": list(o.args)}
                for o in self.candidate.ops
            ],
            "textbook_ns": self.textbook_ns,
            "tiled_ns": self.tiled_ns,
            "speedup": self.speedup,
            "checksum": self.checksum,
        }
