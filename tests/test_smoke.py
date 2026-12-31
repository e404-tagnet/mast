"""Smoke tests: the representation, the bridge, the stopwatch, the eye.

Cheap structural checks. They are not evidence for the claim — only real
measurement on real hardware is. A green run says "the instrument is wired up",
nothing more.
"""

from __future__ import annotations

import random

import pytest

from chert import emit, eye, gen, motif, runner, terrain
from chert.isa import BUFFERS, Candidate, Op


def test_op_rejects_unknown_buffer():
    with pytest.raises(ValueError):
        Op("add", "zz", ("a", "b"))


def test_op_rejects_wrong_arity():
    with pytest.raises(ValueError):
        Op("fma", "a", ("b", "c"))


def test_op_emits_c():
    assert Op("add", "a", ("b", "c")).as_c("i") == "a[i] = b[i] + c[i];"
    assert Op("fma", "a", ("b", "c", "d")).as_c("i") == "a[i] = b[i] * c[i] + d[i];"


def test_candidate_rejects_tile_larger_than_width():
    with pytest.raises(ValueError):
        Candidate(width=64, tile=128, chains=((Op("add", "a", ("b", "c")),),))


def test_candidate_rejects_chains_that_share_a_write():
    with pytest.raises(ValueError, match="not independent"):
        Candidate(
            width=1024,
            tile=128,
            chains=((Op("add", "a", ("b", "c")),), (Op("mul", "a", ("c", "b")),)),
        )


def test_candidate_rejects_cross_chain_read():
    with pytest.raises(ValueError, match="not independent"):
        Candidate(
            width=1024,
            tile=128,
            chains=((Op("add", "a", ("b", "c")),), (Op("mul", "d", ("a", "c")),)),
        )


def test_candidate_rejects_dead_store():
    """A store nothing consumes is deleted by the optimiser, so it is not a program."""
    with pytest.raises(ValueError, match="dead store"):
        Candidate(
            width=1024,
            tile=128,
            chains=((Op("add", "a", ("b", "c")), Op("mul", "a", ("b", "c"))),),
        )


def test_in_place_accumulation_is_live():
    cand = Candidate(
        width=1024,
        tile=128,
        chains=((Op("add", "a", ("b", "c")), Op("fma", "a", ("a", "b", "c"))),),
    )
    assert cand.n_ops == 2


def test_working_set_counts_touched_buffers_only():
    cand = Candidate(1024, 128, ((Op("add", "a", ("b", "c")),),))
    assert cand.touched == ("b", "c", "a")
    assert cand.working_set_bytes == 128 * 8 * 3


def test_shapes_signature_ignores_tile_and_buffers():
    a = Candidate(1024, 128, ((Op("add", "a", ("b", "c")),),))
    b = Candidate(4096, 512, ((Op("add", "d", ("e", "f")),),))
    assert a.shape_signature() == b.shape_signature()


def test_flat_signature_ignores_chain_partition():
    a = Candidate(1024, 128, ((Op("add", "a", ("b", "c")), Op("mul", "d", ("e", "f"))),))
    b = Candidate(1024, 128, ((Op("add", "a", ("b", "c")),), (Op("mul", "d", ("e", "f")),)))
    assert a.flat_signature() == b.flat_signature()


def test_emitted_c_has_three_ways():
    cand = gen.problem("wide-8buf").textbook()
    src = emit.emit_program(cand)
    for name in ("textbook", "scheduled", "ceiling"):
        assert f"static double {name}(" in src


def test_corpus_entries_are_valid_programs():
    for prob in gen.CORPUS:
        cand = prob.textbook()
        assert cand.n_ops == sum(len(c) for c in prob.chains)


def test_random_generator_is_reproducible_and_valid():
    prob = gen.problem("wide-8buf")
    a = [gen.random_candidate(random.Random(7), prob) for _ in range(5)]
    b = [gen.random_candidate(random.Random(7), prob) for _ in range(5)]
    assert [c.signature() for c in a] == [c.signature() for c in b]
    for c in a:  # re-validates independence and liveness
        Candidate(width=c.width, tile=c.tile, chains=c.chains)


def test_motif_and_kpi_are_computed():
    prob = gen.problem("wide-8buf")
    ms = [
        runner.Measurement(prob.textbook(), 1.0, 0.5, 0.4),
        runner.Measurement(prob.textbook(), 1.0, 0.9, 0.8),
    ]
    assert motif.n_grams(ms[0].candidate, n=3)
    kpi = motif.bias_kpi(ms)
    assert kpi["ratio"] == 1.0
    assert kpi["distinct_concepts_expressible"] == 1


def test_eye_renders_svg(tmp_path):
    out = tmp_path / "cand.svg"
    svg = eye.render(gen.problem("wide-8buf").textbook(), out=out)
    assert svg.startswith("<svg")
    assert out.read_text() == svg
    for b in BUFFERS:
        assert f">{b}</text>" in svg
    assert "chain 0" in svg


def test_terrain_refuses_empty_population():
    with pytest.raises(ValueError):
        terrain.render([])


@pytest.mark.slow
def test_real_measurement_runs_three_ways():
    """Compile and run one candidate for real, at a small width for speed."""
    prob = gen.problem("narrow-3buf")
    cand = Candidate(width=1 << 14, tile=1 << 10, chains=prob.chains)
    m = runner.measure(cand, runs=3, reps=5)
    assert m.textbook_ns > 0
    assert m.scheduled_ns > 0
    assert m.ceiling_ns > 0
    assert m.speedup > 0
