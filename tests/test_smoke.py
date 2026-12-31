"""Smoke tests: the representation, the bridge, the stopwatch, the eye.

These are cheap structural checks. They are not evidence for the claim — only
real measurement on real hardware is. A green test run says "the instrument is
wired up", nothing more.
"""

from __future__ import annotations

import random

import pytest

from chert import emit, eye, gen, runner, terrain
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
        Candidate(width=64, tile=128, ops=())


def test_working_set_counts_touched_buffers_only():
    cand = Candidate(1024, 128, (Op("add", "a", ("b", "c")),))
    assert cand.touched == ("b", "c", "a")
    assert cand.working_set_bytes == 128 * 8 * 3


def test_shapes_signature_ignores_tile_and_buffers():
    a = Candidate(1024, 128, (Op("add", "a", ("b", "c")), Op("mul", "a", ("a", "b"))))
    b = Candidate(4096, 512, (Op("add", "d", ("e", "f")), Op("mul", "d", ("d", "e"))))
    assert a.shape_signature() == b.shape_signature()


def test_emitted_c_contains_both_emitters():
    cand = gen.textbook_candidate(4)
    src = emit.emit_program(cand)
    assert "static double textbook(" in src
    assert "static double tiled(" in src
    assert "TILE" in src
    # the representation has no loop primitive; the loop is emitted, not expressed
    for op in cand.ops:
        assert f"{op.dst}[i] = " in src


def test_random_generator_is_reproducible():
    a = [gen.random_candidate(random.Random(7)) for _ in range(3)]
    b = [gen.random_candidate(random.Random(7)) for _ in range(3)]
    assert [c.signature() for c in a] == [c.signature() for c in b]


def test_eye_renders_svg(tmp_path):
    out = tmp_path / "cand.svg"
    svg = eye.render(gen.textbook_candidate(6), out=out)
    assert svg.startswith("<svg")
    assert out.read_text() == svg
    for b in BUFFERS:
        assert f">{b}</text>" in svg


def test_terrain_refuses_empty_population():
    with pytest.raises(ValueError):
        terrain.render([])


@pytest.mark.slow
def test_real_measurement_beats_nothing():
    """Compile and run one candidate for real, with a small width for speed."""
    cand = Candidate(
        width=1 << 14,
        tile=1 << 10,
        ops=gen.textbook_candidate(8).ops,
    )
    m = runner.measure(cand, runs=3, reps=5)
    assert m.textbook_ns > 0
    assert m.tiled_ns > 0
    assert m.speedup > 0
