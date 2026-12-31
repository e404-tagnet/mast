"""Motif extraction — the assemblage, read as a fossil record.

A language is not authored. It is the record of what kept working. So the
question is not "what should the syntax look like", it is "which shapes recur
among the candidates that measured well", and then: "how many of those shapes are
just human furniture wearing a different hat".

Both answers are computed, not asserted.
"""

from __future__ import annotations

from collections import Counter

from .isa import ARITY, Candidate, Measurement


def n_grams(cand: Candidate, n: int = 3) -> Counter:
    """Contiguous runs of operation kinds *within* a chain.

    Within a chain, not across, because across chains there is no sequence — that
    is what independent means.
    """
    out: Counter = Counter()
    for chain in cand.chains:
        kinds = [op.kind for op in chain]
        for i in range(len(kinds) - n + 1):
            out[tuple(kinds[i : i + n])] += 1
    return out


def corpus_motifs(ms: list[Measurement], n: int = 3, keep: float = 0.5) -> Counter:
    """Motifs weighted by how often they appear among the better half.

    Weighting by performance rather than by raw frequency is the point: a shape
    that only appears in slow candidates is not a tradition, it is a mistake
    repeated.
    """
    if not ms:
        return Counter()
    cut = sorted(m.speedup for m in ms)[int(len(ms) * (1 - keep))]
    out: Counter = Counter()
    for m in ms:
        if m.speedup >= cut:
            for gram, count in n_grams(m.candidate, n).items():
                out[gram] += count
    return out


def bias_kpi(ms: list[Measurement], n: int = 3, top: int = 10) -> dict:
    """How much of the recurring structure is still human furniture.

    Every motif here is a sequence of elementwise ops over flat buffers, so every
    motif is, unavoidably, the human concept *map*. That is not a defect in the
    measurement — it is the measurement. The vocabulary cannot say anything else,
    and this number is how large that hole is.
    """
    motifs = corpus_motifs(ms, n=n).most_common(top)
    total = sum(c for _, c in motifs)
    if not total:
        return {"motifs": 0, "occurrences": 0, "elementwise": 0, "ratio": 0.0}

    elementwise = sum(c for gram, c in motifs if all(k in ARITY for k in gram))
    chains = {len(m.candidate.chains) for m in ms}
    return {
        "motifs": len(motifs),
        "occurrences": total,
        "elementwise": elementwise,
        "ratio": elementwise / total,
        "distinct_concepts_expressible": 1,
        "note": (
            "every motif is a sequence of elementwise ops over flat buffers, i.e. "
            "the human concept 'map'. ratio 1.0 means the representation can still "
            "express exactly one concept, however it is arranged."
        ),
        "chain_counts": sorted(chains),
    }


def convergence(ms_a: list[Measurement], ms_b: list[Measurement], quartile: float = 0.25) -> dict:
    """Do two independent lineages find the same shapes?

    Convergence is the only evidence that a recurring structure is real rather
    than an artefact of one generator. Divergence is not a failure — it is a
    measurement of how much of the result was the sampler.
    """
    def top(ms):
        ms = sorted(ms, key=lambda m: m.speedup, reverse=True)
        k = max(1, int(len(ms) * quartile))
        return {m.candidate.flat_signature() for m in ms[:k]}

    a, b = top(ms_a), top(ms_b)
    shared = a & b
    return {
        "top_k": len(a),
        "shared": len(shared),
        "jaccard": len(shared) / len(a | b) if (a | b) else 0.0,
    }


def format_motifs(motifs: Counter, limit: int = 8) -> str:
    lines = []
    for gram, count in motifs.most_common(limit):
        lines.append(f"    {' · '.join(gram):<28} ×{count}")
    return "\n".join(lines) if lines else "    (none)"
