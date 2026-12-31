"""SPEC-040: particles move as the sums done by hand."""

from typing import Any

import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from texture_gen.core.particle import MAX_TICKS, curve, most_alive, play, tint_at
from texture_gen.domain.particle import ParticleMotion

STILL = {"lifetime": [21, 21], "speed": [0, 0], "drag": 1}


def _motion(**fields: Any) -> ParticleMotion:
    return ParticleMotion.model_validate(STILL | fields)


# --- CA2 -------------------------------------------------------------------------------------
def test_free_fall() -> None:
    ticks = play(_motion(gravity=1, emitter={"count": 1}))
    heights = [tick.positions[0, 1] for tick in ticks]
    # 0.04 more speed each tick: 0.04 × (1 + 2 + … + n)
    assert heights == pytest.approx([-0.02 * n * (n + 1) for n in range(21)])


def test_drag_slows_down() -> None:
    motion = _motion(direction="given", velocity=[0.5, 0, 0], drag=0.8, emitter={"count": 1})
    along = [tick.positions[0, 0] for tick in play(motion)]
    assert along == pytest.approx([0.5 * (1 - 0.8**n) / 0.2 for n in range(21)])


def test_swirl_goes_around_the_center() -> None:
    motion = _motion(swirl=18, emitter={"shape": "ring", "size": [4, 0, 4], "count": 5})
    ticks = play(motion)
    for tick in ticks:
        assert np.hypot(tick.positions[:, 0], tick.positions[:, 2]) == pytest.approx(2)
    assert ticks[10].positions == pytest.approx(-ticks[0].positions, abs=1e-9)
    assert ticks[20].positions == pytest.approx(ticks[0].positions, abs=1e-9)


@pytest.mark.parametrize(
    ("shape", "check"),
    [
        ("point", lambda p: np.allclose(p, 0)),
        ("sphere", lambda p: np.allclose(((p / [1, 2, 3]) ** 2).sum(axis=1), 1)),
        (
            "ring",
            lambda p: (
                np.allclose(p[:, 1], 0) and np.allclose((p[:, 0]) ** 2 + (p[:, 2] / 3) ** 2, 1)
            ),
        ),
        ("box", lambda p: (np.abs(p) <= [1, 2, 3]).all() and np.abs(p[:, 0]).max() > 0.9),
        ("line", lambda p: np.allclose(p[:, 1], 2 * p[:, 0]) and np.allclose(p[:, 2], 3 * p[:, 0])),
    ],
)
def test_where_they_are_born(shape: str, check: Any) -> None:
    emitter = {"shape": shape, "size": [2, 4, 6], "count": 200}
    assert check(play(_motion(emitter=emitter))[0].positions)


@pytest.mark.parametrize(("direction", "grows"), [("outward", True), ("inward", False)])
def test_outward_and_inward(direction: str, grows: bool) -> None:
    motion = _motion(
        direction=direction, speed=[0.05, 0.05], emitter={"shape": "sphere", "size": [4, 4, 4]}
    )
    ticks = play(motion)
    far = [np.linalg.norm(tick.positions, axis=1) for tick in ticks]
    assert far[10] == pytest.approx(2.5 if grows else 1.5)


def test_spread_strays_up_to_its_angle() -> None:
    motion = _motion(direction="up", speed=[1, 1], spread=30, emitter={"count": 400})
    moved = play(motion)[1].positions
    angles = np.degrees(np.arccos(moved[:, 1]))
    assert angles.max() <= 30 + 1e-6
    assert angles.max() > 27


def test_bursts_repeat_and_the_last_one_ends() -> None:
    motion = _motion(lifetime=[5, 5], emitter={"count": 2, "every": 10})
    alive = [len(tick) for tick in play(motion)]
    assert alive[:12] == [2, 2, 2, 2, 2, 0, 0, 0, 0, 0, 2, 2]
    assert alive[-1] == 2
    assert len(play(_motion(lifetime=[400, 400]))) == MAX_TICKS


def test_most_alive() -> None:
    assert most_alive(_motion(emitter={"count": 7})) == 7
    assert most_alive(_motion(lifetime=[10, 30], emitter={"count": 7, "every": 4})) == 56


# --- CA4 -------------------------------------------------------------------------------------
def test_curves_at_birth_middle_and_end() -> None:
    life = np.array([0, 0.25, 0.5, 1])
    assert curve(((0, 0), (0.5, 2), (1, 1)), life) == pytest.approx([0, 1, 2, 1])
    motion = _motion(tint=[[0, "#ff0000"], [1, "#0000ff"]])
    assert tint_at(motion, np.array([0, 0.5, 1])) == pytest.approx(
        np.array([[1, 0, 0], [0.5, 0, 0.5], [0, 0, 1]])
    )
    ticks = play(motion)
    assert ticks[0].life[0] == 0
    assert ticks[10].life[0] == pytest.approx(0.5)
    assert ticks[-1].life[0] == 1


# --- CA5 -------------------------------------------------------------------------------------
def test_frames_along_the_age() -> None:
    motion = _motion(lifetime=[8, 8], emitter={"count": 1})
    assert [int(tick.frames[0]) for tick in play(motion, 4)] == [0, 0, 1, 1, 2, 2, 3, 3]


def test_frames_in_a_loop() -> None:
    motion = _motion(lifetime=[8, 8], frames="loop", frame_ticks=1, emitter={"count": 1})
    assert [int(tick.frames[0]) for tick in play(motion, 3)] == [0, 1, 2, 0, 1, 2, 0, 1]


def test_frames_at_random_stay() -> None:
    ticks = play(_motion(frames="random", emitter={"count": 60}), 3)
    assert set(ticks[0].frames) == {0, 1, 2}
    assert all((tick.frames == ticks[0].frames).all() for tick in ticks)


# --- Properties ------------------------------------------------------------------------------
@given(seed=st.integers(0, 1000), frames=st.integers(1, 9), short=st.integers(1, 12))
def test_the_same_seed_gives_the_same_effect(seed: int, frames: int, short: int) -> None:
    motion = _motion(lifetime=[short, 14], speed=[0, 0.2], spin=[-9, 9], drag=0.9)
    first, again = play(motion, frames, seed), play(motion, frames, seed)
    assert len(first) == len(again)
    for one, two in zip(first, again, strict=True):
        assert (one.positions == two.positions).all()
        assert (one.angles == two.angles).all()
        assert ((one.life >= 0) & (one.life <= 1)).all()
        assert ((one.frames >= 0) & (one.frames < frames)).all()


# --- Errors ----------------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("fields", "message"),
    [
        ({"speed": [0.2, 0.1]}, "write the smaller number first: [0.1, 0.2]"),
        ({"lifetime": [0, 4]}, "at least 1 tick"),
        ({"scale": [[0.5, 1], [0.2, 1]]}, "each after the last"),
        ({"alpha": [[0, 2]]}, "from 0 (not seen) to 1 (solid)"),
        ({"direction": "given"}, "go together"),
        ({"velocity": [0, 1, 0]}, "go together"),
    ],
)
def test_errors_say_what_to_change(fields: dict[str, Any], message: str) -> None:
    with pytest.raises(ValidationError) as caught:
        _motion(**fields)
    assert message in str(caught.value)
