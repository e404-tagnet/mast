"""Blind generation. Deliberately stupid.

No cleverness lives here on purpose: a smart mutation operator is a human opinion
holding a keyboard. Random sampling gives the terrain's baseline distribution
before any steering — which is the thing you cannot get back later.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from .isa import BUFFERS, TILES, Candidate, Op

# 8M doubles = 64 MiB per buffer. Deliberately far larger than this machine's
# 16 MiB last-level cache: at 8 MiB per buffer, three of them fit in L3 and stay
# resident across repetitions, which contaminates the comparison. Churn stops the
# compiler hoisting but cannot evict data, so the buffer has to be big enough that
# residency is impossible.
WIDTH = 1 << 23


@dataclass(frozen=True, slots=True)
class Problem:
    """A corpus entry: a fixed computation, written the textbook way.

    Every representation is compared against the same fixed human form, so a
    difference in speed cannot come from a difference in work.
    """

    name: str
    width: int
    chains: tuple[tuple[Op, ...], ...]

    def textbook(self) -> Candidate:
        """The default human arrangement: full-width, one pass per operation."""
        return Candidate(width=self.width, tile=self.width, chains=self.chains)


# Three problems, three different memory pressures. One problem shape produces a
# language with one sentence in it, so the corpus has to disagree with itself.
CORPUS: tuple[Problem, ...] = (
    Problem(
        name="narrow-3buf",
        width=WIDTH,
        chains=(
            (
                Op("add", "a", ("b", "c")),
                Op("fma", "a", ("a", "c", "b")),
                Op("mul", "a", ("a", "b")),
            ),
        ),
    ),
    Problem(
        name="mid-6buf",
        width=WIDTH,
        chains=(
            (
                Op("add", "a", ("b", "e")),
                Op("mul", "d", ("e", "f")),
                Op("fma", "a", ("d", "a", "b")),
            ),
        ),
    ),
    # demands a cross-lane fold: nothing in a pure map can sum across lanes
    Problem(
        name="fold-tail",
        width=WIDTH,
        chains=(
            (
                Op("add", "a", ("b", "e")),
                Op("fma", "a", ("a", "b", "e")),
                Op("red", "s0", ("a",)),
            ),
        ),
    ),
    # demands a shuffle: data must move between lanes before it is used
    Problem(
        name="shuffle-map",
        width=WIDTH,
        chains=(
            (
                Op("perm", "d", ("e",), param="xor1"),
                Op("add", "a", ("d", "b")),
                Op("fma", "a", ("a", "d", "e")),
            ),
        ),
    ),
    Problem(
        name="wide-8buf",
        width=WIDTH,
        chains=(
            (
                Op("add", "a", ("b", "e")),
                Op("mul", "d", ("e", "f")),
                Op("fma", "a", ("d", "a", "e")),
                Op("sub", "g", ("d", "a")),
                Op("mul", "h", ("g", "f")),
            ),
        ),
    ),
)


def problem(name: str) -> Problem:
    for p in CORPUS:
        if p.name == name:
            return p
    raise KeyError(f"no such problem: {name!r}")


def _random_chain(
    rng: random.Random, write_bufs: tuple[str, ...], readers: tuple[str, ...], n_ops: int
) -> tuple[Op, ...]:
    """A live straight-line strand: nothing it writes goes unconsumed.

    Liveness is enforced by construction, not by rejection sampling: a buffer may
    only be rewritten once something has read the value it currently holds. That
    keeps the space free of dead stores, which the optimiser would delete and
    which would therefore measure the optimiser instead of the schedule.
    """
    ops: list[Op] = []
    readable = list(readers)
    written: set[str] = set()
    consumed: dict[str, bool] = {b: True for b in write_bufs}

    for _ in range(n_ops):
        dst = rng.choice(write_bufs)
        pool = [b for b in (*readable, *write_bufs) if b != dst]
        if not pool:
            pool = [dst]
        kind = rng.choice(["add", "sub", "mul", "fma", "fma"])
        arity = 3 if kind == "fma" else 2
        args = tuple(rng.choice(pool) for _ in range(arity))
        # in-place accumulation half the time: the most common real form
        if rng.random() < 0.5:
            args = (dst, *args[1:])
        op = Op(kind=kind, dst=dst, args=args)
        for a in args:
            consumed[a] = True
        written.add(dst)
        consumed[dst] = False
        if dst not in readable:
            readable.append(dst)
        ops.append(op)
    return tuple(ops)


def random_candidate(rng: random.Random, prob: Problem) -> Candidate:
    """A blind candidate: a random partition of buffers into independent chains."""
    pool = list(BUFFERS)
    rng.shuffle(pool)

    n_chains = rng.choice([1, 1, 2, 2, 3])
    writers = pool[:n_chains]
    readers = tuple(pool[n_chains:])
    if not readers:  # a chain needs something to read
        readers = (pool[0],)

    chains = []
    for w in writers:
        write_bufs = (w,) if rng.random() < 0.6 else tuple(
            b for b in pool if b not in readers
        )
        chain = list(_random_chain(rng, write_bufs, readers, rng.randint(1, 4)))
        # a shuffle at the head: data moves between lanes before any arithmetic
        if rng.random() < 0.30 and len(chain[0].args) >= 1:
            chain[0] = Op("perm", w, (chain[0].args[0],),
                          param=rng.choice(["xor1", "xor2", "xor4"]))
        chains.append(tuple(chain))

    # one chain may end in a fold: the only way a value may cross every lane
    if rng.random() < 0.35:
        i = rng.randrange(len(chains))
        chains[i] = chains[i] + (Op("red", "s0", (chains[i][0].dst,)),)

    tile = min(rng.choice(TILES), prob.width)
    try:
        return Candidate(width=prob.width, tile=tile, chains=tuple(chains))
    except ValueError:
        # fall back to the textbook arrangement rather than emit an invalid one
        return Candidate(width=prob.width, tile=tile, chains=prob.chains)


def grid_candidates(prob: Problem) -> list[Candidate]:
    """Every tile in the vocabulary over one fixed schedule.

    Isolates the one variable a human eye cannot judge: how much working set to
    touch before moving on. The degenerate tiling — one tile spanning the whole
    array — is deliberately excluded: it is the textbook arrangement wearing the
    scheduled form, and it produces a timing the harness flags as physically
    impossible (see docs/02-second-measurement.md).
    """
    return [
        Candidate(width=prob.width, tile=min(t, prob.width), chains=prob.chains)
        for t in TILES
        if t < prob.width
    ]


def split_chains(prob: Problem, n: int = 2) -> Candidate:
    """The same idea in n independent strands on distinct buffers.

    Used by the eye, not by the comparison: these chains are *new* work rather
    than the corpus computation split up, because splitting a dependent stream
    would break independence by definition.
    """
    pool = list(BUFFERS)
    writers = pool[:n]
    readers = pool[n:]
    if len(readers) < 2:
        return prob.textbook()

    chains = []
    for i, w in enumerate(writers):
        r1 = readers[(2 * i) % len(readers)]
        r2 = readers[(2 * i + 1) % len(readers)]
        chains.append(
            (
                Op("add", w, (r1, r2)),
                Op("fma", w, (w, r1, r2)),
                Op("mul", w, (w, r2)),
            )
        )
    return Candidate(width=prob.width, tile=4096, chains=tuple(chains))