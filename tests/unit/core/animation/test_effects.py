"""SPEC-029 CA2: calculated movements that close the cycle."""

from typing import Any

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from texture_gen.core.animation import apply_effects
from texture_gen.domain.animation import Animation, Effect
from texture_gen.domain.types import Face, RGBAImage
from texture_gen.errors import SpecError

GLOW, STONE = (120, 60, 200, 255), (90, 90, 95, 255)


def _drawing(size: int = 16) -> RGBAImage:
    img = np.zeros((size, size, 4), dtype=np.uint8)
    img[2:14, 3:13] = STONE
    img[5:9, 6:10] = GLOW
    img[2, 3] = (200, 40, 40, 128)
    return img


def _effects(*effects: dict[str, Any]) -> tuple[Effect, ...]:
    return Animation.model_validate({"effects": list(effects)}).effects


def _move(count: int, *effects: dict[str, Any], **kwargs: Any) -> tuple[RGBAImage, ...]:
    return apply_effects([_drawing()] * count, _effects(*effects), **kwargs)


def _change(a: RGBAImage, b: RGBAImage) -> float:
    return float(np.abs(a.astype(int) - b.astype(int)).sum())


effects = st.sampled_from(
    [
        {"type": "scroll", "y": 1},
        {"type": "scroll", "x": -1, "y": 2},
        {"type": "pulse", "amount": 0.3},
        {"type": "pulse", "amount": -0.2},
        {"type": "shine", "width": 4},
        {"type": "flicker", "amount": 2},
    ]
)


@settings(max_examples=40, deadline=None)
@given(effect=effects, count=st.sampled_from([4, 8, 16]), seed=st.integers(0, 50))
def test_the_cycle_closes_without_a_jump(effect: dict[str, Any], count: int, seed: int) -> None:
    frames = _move(count, effect, seed=seed)
    steps = [_change(frames[i], frames[i + 1]) for i in range(count - 1)]
    assert len(frames) == count
    assert max(steps) > 0
    slack = 1.35 if effect["type"] == "flicker" else 1.0  # its rows move by whole pixels
    assert _change(frames[-1], frames[0]) <= slack * max(steps)


@pytest.mark.parametrize("kind", ["pulse", "shine"])
def test_the_first_frame_is_the_drawing(kind: str) -> None:
    np.testing.assert_array_equal(_move(6, {"type": kind})[0], _drawing())


def test_scroll_slides_whole_pixels_and_wraps() -> None:
    frames = _move(8, {"type": "scroll", "y": 1})
    np.testing.assert_array_equal(frames[1], np.roll(_drawing(), 2, axis=0))
    np.testing.assert_array_equal(frames[7], np.roll(_drawing(), 14, axis=0))


def test_scroll_in_uneven_steps_says_how_many_frames_fit() -> None:
    with pytest.raises(SpecError, match="use 2, 4, 8, 16 frames"):
        _move(6, {"type": "scroll", "y": 1})


def test_pulse_moves_only_the_colors_asked_for() -> None:
    drawing = _drawing()
    frames = _move(4, {"type": "pulse", "colors": ["g"]}, tones={"g": [GLOW[:3]]})
    glow = np.all(drawing == GLOW, axis=-1)
    np.testing.assert_array_equal(frames[2][~glow], drawing[~glow])
    assert (frames[2][glow][:, :3].astype(int) > drawing[glow][:, :3]).all()
    np.testing.assert_array_equal(frames[1], frames[3])
    by_hex = _move(4, {"type": "pulse", "colors": ["#783cc8"]})
    np.testing.assert_array_equal(by_hex[2], frames[2])


def test_pulse_finds_its_colors_after_another_effect() -> None:
    shine, pulse = {"type": "shine", "width": 16}, {"type": "pulse", "colors": ["g"]}
    tones = {"g": [GLOW[:3]]}
    both = _move(8, {"type": "scroll", "y": 1}, shine, pulse, tones=tones)
    without = _move(8, {"type": "scroll", "y": 1}, shine, tones=tones)
    glow = np.all(np.roll(_drawing(), 8, axis=0) == GLOW, axis=-1)
    assert (both[4][glow] != without[4][glow]).any()
    np.testing.assert_array_equal(both[4][~glow], without[4][~glow])


@pytest.mark.parametrize("color", ["z", "#12"])
def test_an_unknown_pulse_color_is_explained(color: str) -> None:
    with pytest.raises(SpecError, match=color):
        _move(4, {"type": "pulse", "colors": [color]}, tones={"g": [(1, 2, 3)]})


def test_shine_crosses_from_the_top_left() -> None:
    drawing = _drawing()
    centers = []
    for frame in _move(12, {"type": "shine", "width": 2}):
        lit = np.argwhere((frame != drawing).any(axis=-1))
        if len(lit):
            centers.append(lit.sum(axis=1).mean())
    assert len(centers) >= 9
    assert centers == sorted(centers)


def test_flicker_keeps_the_base_and_follows_the_seed() -> None:
    frames = _move(8, {"type": "flicker", "amount": 3}, seed=1)
    for frame in frames:
        np.testing.assert_array_equal(frame[-3:], _drawing()[-3:])
    assert any(not np.array_equal(frame[:6], _drawing()[:6]) for frame in frames)
    again = _move(8, {"type": "flicker", "amount": 3}, seed=1)
    other = _move(8, {"type": "flicker", "amount": 3}, seed=2)
    assert all(np.array_equal(a, b) for a, b in zip(frames, again, strict=True))
    assert not all(np.array_equal(a, b) for a, b in zip(frames, other, strict=True))


def test_transparency_is_kept() -> None:
    for kind in ("pulse", "shine"):
        for frame in _move(5, {"type": kind}):
            np.testing.assert_array_equal(frame[..., 3], _drawing()[..., 3])


def test_an_area_limits_the_movement() -> None:
    drawing = _drawing()
    frames = _move(4, {"type": "scroll", "x": 1, "area": [6, 5, 4, 4]}, {"type": "pulse"})
    outside = np.ones((16, 16), dtype=bool)
    outside[5:9, 6:10] = False
    moved = _move(4, {"type": "scroll", "x": 1, "area": [6, 4, 4, 4]})
    np.testing.assert_array_equal(moved[1][9:], drawing[9:])
    assert not np.array_equal(frames[2], drawing)
    with pytest.raises(SpecError, match="goes past the 16x16"):
        _move(4, {"type": "pulse", "area": [10, 10, 8, 8]})


def test_faces_limit_the_movement() -> None:
    effect = {"type": "pulse", "faces": ["front"]}
    still = _move(4, effect, face=Face.SIDE)
    assert all(np.array_equal(frame, _drawing()) for frame in still)
    assert not np.array_equal(_move(4, effect, face=Face.FRONT)[2], _drawing())
