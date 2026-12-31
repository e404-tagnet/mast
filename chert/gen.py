"""Blind generation. Deliberately stupid.

No cleverness lives here on purpose: a smart mutation operator is a human
opinion holding a keyboard. Random sampling gives you the terrain's baseline
distribution before any steering, which is the thing you cannot get back later.
"""

from __future__ import annotations

import random

from .isa import BUFFERS, TILES, Candidate, Op

WIDTH = 1 << 20  # 1M doubles = 8 MiB per buffer: far larger than any cache


def random_candidate(rng: random.Random, n_ops: int | None = None) -> Candidate:
    n = n_ops or rng.randint(6, 14)
    ops: list[Op] = []
    for _ in range(n):
        kind = rng.choice(["add", "sub", "mul", "fma", "fma"])
        arity = 3 if kind == "fma" else 2
        dst = rng.choice(BUFFERS)
        pool = [b for b in BUFFERS if b not in (dst,)]
        args = tuple(rng.choice(pool) for _ in range(arity))
        ops.append(Op(kind=kind, dst=dst, args=args))
    tile = rng.choice(TILES)
    return Candidate(width=WIDTH, tile=min(tile, WIDTH), ops=tuple(ops))


def textbook_candidate(n_ops: int = 10) -> Candidate:
    """The cookbook dish: full-width, one pass per operation, canonical order."""
    ops = (
        Op("add", "a", ("b", "c")),
        Op("mul", "d", ("a", "e")),
        Op("fma", "f", ("d", "b", "c")),
        Op("sub", "g", ("f", "a")),
        Op("add", "h", ("g", "d")),
        Op("mul", "a", ("h", "b")),
        Op("fma", "c", ("a", "g", "e")),
        Op("add", "b", ("c", "f")),
        Op("sub", "e", ("b", "h")),
        Op("mul", "d", ("e", "g")),
    )[:n_ops]
    return Candidate(width=WIDTH, tile=WIDTH, ops=ops)


def grid_candidates(n_ops: int = 10):
    """Every tile in the vocabulary over one fixed schedule.

    Isolates the one variable a human eye cannot judge: how much working set to
    touch before moving on.
    """
    base = textbook_candidate(n_ops)
    return [Candidate(width=WIDTH, tile=t, ops=base.ops) for t in (*TILES, WIDTH)]
