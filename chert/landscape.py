"""The folding view: is there a native fold, or is the landscape flat?

The machine's cost landscape is treated the way a protein's energy landscape is:
a surface with minima, and structure emerges by relaxing into one. That framing
buys three questions that a score alone cannot ask.

* **Basin stability** — do independent starting points relax to the same fold? A
  minimum reached from different random initialisations is real. A "best result"
  that only one seed finds is a lucky sample.
* **Degeneracy** — how many *different* shapes reach essentially the same cost? A
  unique native fold means the arrangement is constrained by the machine and a
  canonical form could exist. A flat valley with a thousand equal-cost folds means
  there is nothing for a language to be, and the whole idea of a canonical form is
  an illusion.
* **Ruggedness** — how much does cost move when the shape moves by one operation?
  A smooth surface can be relaxed into by climbing down. A needle-strewn one can
  only be searched, and blind search will not find the global minimum.
"""

from __future__ import annotations

from statistics import mean

from .isa import Measurement


def _dist(a: Measurement, b: Measurement) -> int:
    sa, sb = a.candidate.flat_signature(), b.candidate.flat_signature()
    n = min(len(sa), len(sb))
    return sum(1 for i in range(n) if sa[i] != sb[i]) + abs(len(sa) - len(sb))


def degeneracy(ms: list[Measurement], tol: float = 0.05) -> dict:
    """How many distinct shapes get within `tol` of the best measured cost?"""
    if not ms:
        return {"n": 0, "distinct_near_best": 0, "ratio": 0.0}
    best = min(m.ceiling_ratio for m in ms)
    near = [m for m in ms if m.ceiling_ratio <= best * (1 + tol)]
    shapes = {m.candidate.flat_signature() for m in near}
    return {
        "n": len(ms),
        "n_near_best": len(near),
        "distinct_near_best": len(shapes),
        # 1.0 means every near-best candidate is a different shape: no canonical form
        "ratio": len(shapes) / len(near) if near else 0.0,
    }


def ruggedness(ms: list[Measurement], rng: int = 600) -> dict:
    """Cost movement per one-step shape change.

    Pairs are sampled rather than enumerated: 96 candidates is 4 560 pairs and the
    answer does not need all of them.
    """
    if len(ms) < 3:
        return {"pairs": 0, "step1_spread": 0.0, "far_spread": 0.0, "ratio": 0.0}

    step1, far = [], []
    count = 0
    for i in range(len(ms)):
        for j in range(i + 1, len(ms)):
            count += 1
            if count > rng:
                break
            a, b = ms[i], ms[j]
            scale = (a.ceiling_ratio + b.ceiling_ratio) / 2
            rel = abs(a.ceiling_ratio - b.ceiling_ratio) / scale if scale else 0.0
            d = _dist(a, b)
            if d == 1:
                step1.append(rel)
            elif d >= 3:
                far.append(rel)
    s1 = mean(step1) if step1 else 0.0
    sf = mean(far) if far else 0.0
    return {
        "pairs": count,
        "n_step1": len(step1),
        "step1_spread": s1,
        "far_spread": sf,
        # near 1.0: one edit costs as much as many, i.e. the surface is a needle
        # field and gradient-style relaxation cannot work. Near 0: smooth, walkable.
        "ratio": (s1 / sf) if sf else 0.0,
    }


def basin_stability(ms_a: list[Measurement], ms_b: list[Measurement],
                    quartile: float = 0.25) -> dict:
    """Do two independent lineages relax into the same basin?"""
    def top(ms):
        ordered = sorted(ms, key=lambda m: m.ceiling_ratio)[: max(1, int(len(ms) * quartile))]
        return {m.candidate.flat_signature() for m in ordered}

    a, b = top(ms_a), top(ms_b)
    shared = a & b
    return {
        "top_k": len(a),
        "shared": len(shared),
        "jaccard": len(shared) / len(a | b) if (a | b) else 0.0,
    }


def report(ms_plain: list[Measurement], ms_churn: list[Measurement] | None = None) -> dict:
    """Everything the folding view asks about one population."""
    out = {
        "n": len(ms_plain),
        "degeneracy": degeneracy(ms_plain),
        "ruggedness": ruggedness(ms_plain),
        "pure_map_fraction": (
            sum(1 for m in ms_plain if m.candidate.is_pure_map) / len(ms_plain)
            if ms_plain else 0.0
        ),
    }
    return out
