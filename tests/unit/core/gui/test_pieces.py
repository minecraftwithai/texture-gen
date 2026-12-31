"""SPEC-041: pieces stretch, fill and repeat as in the game."""

from typing import Any

import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st

from texture_gen.core.gui import filled, same_light, seams, stretched
from texture_gen.domain.gui import Stretch


def _noise(width: int, height: int, seed: int = 0) -> Any:
    img = np.random.default_rng(seed).integers(0, 256, (height, width, 4), dtype=np.uint8)
    img[..., 3] = 255
    return img


def _plain(width: int, height: int, color: tuple[int, int, int] = (90, 80, 70)) -> Any:
    return np.full((height, width, 4), (*color, 255), dtype=np.uint8)


# --- CA2 -------------------------------------------------------------------------------------
@given(
    borders=st.tuples(*[st.integers(0, 4)] * 4),
    middle=st.tuples(st.integers(1, 5), st.integers(1, 5)),
    extra=st.tuples(st.integers(0, 30), st.integers(0, 30)),
)
def test_corners_never_change(
    borders: tuple[int, int, int, int], middle: tuple[int, int], extra: tuple[int, int]
) -> None:
    left, top, right, bottom = borders
    img = _noise(left + right + middle[0], top + bottom + middle[1])
    size = left + right + extra[0] or 1, top + bottom + extra[1] or 1
    big = stretched(img, Stretch(type="nine_slice", border=borders), size)
    assert big.shape == (size[1], size[0], 4)
    height, width = img.shape[:2]
    assert (big[:top, :left] == img[:top, :left]).all()
    assert (big[:top, size[0] - right :] == img[:top, width - right :]).all()
    assert (big[size[1] - bottom :, :left] == img[height - bottom :, :left]).all()
    assert (
        big[size[1] - bottom :, size[0] - right :] == img[height - bottom :, width - right :]
    ).all()


def test_edges_and_middle_repeat() -> None:
    img = _noise(8, 8)
    big = stretched(img, Stretch(type="nine_slice", border=2), (12, 8))
    assert (big[:, 2:6] == img[:, 2:6]).all()
    assert (big[:, 6:10] == img[:, 2:6]).all()
    assert (stretched(img, Stretch(type="nine_slice", border=2), (8, 8)) == img).all()


def test_tile_and_stretch() -> None:
    img = _noise(3, 2)
    assert (stretched(img, Stretch(type="tile"), (6, 4)) == np.tile(img, (2, 2, 1))).all()
    grown = np.repeat(np.repeat(img, 2, axis=0), 2, axis=1)
    assert (stretched(img, Stretch(type="stretch"), (6, 4)) == grown).all()


# --- CA4 -------------------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("direction", "half"),
    [
        ("right", np.s_[:, :4]),
        ("left", np.s_[:, 4:]),
        ("down", np.s_[:4, :]),
        ("up", np.s_[4:, :]),
    ],
)
def test_bars_fill_to_their_side(direction: Any, half: Any) -> None:
    empty, full = _plain(8, 8, (0, 0, 0)), _plain(8, 8, (200, 0, 0))
    assert (filled(empty, full, direction, 0) == empty).all()
    assert (filled(empty, full, direction, 1) == full).all()
    red = filled(empty, full, direction, 0.5)[..., 0] == 200
    assert red.sum() == 32
    assert red[half].all()


# --- Seams and states ------------------------------------------------------------------------
def test_a_plain_piece_has_no_seam() -> None:
    img = _plain(8, 8)
    img[0], img[:, 0] = (0, 0, 0, 255), (0, 0, 0, 255)
    assert seams(img, Stretch(type="nine_slice", border=1)) == ([], [])


def test_a_gradient_shows_where_it_repeats() -> None:
    img = _plain(10, 10)
    img[4, 1:9, :3] = np.arange(20, 180, 20)[:, None]
    rows, columns = seams(img, Stretch(type="nine_slice", border=1))
    assert rows == [4]
    assert columns == []
    assert seams(img.transpose(1, 0, 2), Stretch(type="nine_slice", border=1)) == ([], [4])
    assert seams(img, Stretch(type="stretch")) == ([], [])


def test_same_light() -> None:
    normal = _plain(4, 4, (200, 60, 60))
    assert same_light(normal, normal)
    assert same_light(normal, _plain(4, 4, (0, 137, 60)))
    assert not same_light(normal, _plain(4, 4, (240, 150, 150)))
    hole = normal.copy()
    hole[1, 1] = 0
    assert not same_light(normal, hole)
