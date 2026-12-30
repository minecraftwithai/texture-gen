"""SPEC-028: shapes that thicken and thin along an axis."""

from typing import Any

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from numpy.typing import NDArray
from pydantic import ValidationError
from scipy import ndimage

from texture_gen.core.compose import drawing_cells
from texture_gen.domain.compose import ComposeSpec, Taper

EIGHT = np.ones((3, 3), dtype=bool)
CENTER = 20


def _cells(size: int = 41, **taper: Any) -> NDArray[np.str_]:
    data = {"section": "abc", "widths": [[0, 5]]} | taper
    return drawing_cells(Taper.model_validate(data), size, size)


def _toward(dx: int, dy: int, reach: int = 12) -> list[list[int]]:
    """An axis through the center of the canvas."""
    return [
        [CENTER - dx * reach, CENTER - dy * reach],
        [CENTER + dx * reach, CENTER + dy * reach],
    ]


widths = st.lists(
    st.tuples(st.integers(0, 100).map(lambda n: n / 100), st.floats(0.5, 12)),
    min_size=1,
    max_size=5,
    unique_by=lambda w: w[0],
).map(sorted)


# --- CA1 -------------------------------------------------------------------------------------
@settings(max_examples=60, deadline=None)
@given(widths=widths, cap=st.sampled_from(["flat", "round"]), smooth=st.booleans())
def test_both_sides_always_match(widths: Any, cap: str, smooth: bool) -> None:
    extra = {"widths": widths, "cap": cap, "smooth": smooth}
    flat = _cells(points=_toward(1, 0), **extra) != "."
    np.testing.assert_array_equal(flat, flat[::-1])
    upright = _cells(points=_toward(0, -1), **extra) != "."
    np.testing.assert_array_equal(upright, upright[:, ::-1])
    rising = _cells(points=_toward(1, -1), **extra) != "."
    np.testing.assert_array_equal(rising, rising[::-1, ::-1].T)
    falling = _cells(points=_toward(1, 1), **extra) != "."
    np.testing.assert_array_equal(falling, falling.T)
    np.testing.assert_array_equal(np.rot90(flat), upright)
    np.testing.assert_array_equal(falling, rising[::-1])


def test_an_even_width_has_its_axis_between_two_columns() -> None:
    cells = _cells(12, points=[[5.5, 1], [5.5, 10]], widths=[[0, 4]], section="ab")
    assert ["".join(row) for row in cells[1:11]] == ["....aabb...."] * 10
    assert set(cells[0]) == set(cells[11]) == {"."}


# --- CA2 -------------------------------------------------------------------------------------
@pytest.mark.parametrize("width", [1, 2, 3, 4, 5, 7, 10])
def test_the_width_is_the_one_asked_for(width: int) -> None:
    column = _cells(points=_toward(1, 0), widths=[[0, width]])[:, CENTER]
    assert abs((column != ".").sum() - width) <= 1
    diagonal = np.fliplr(_cells(points=_toward(1, -1), widths=[[0, width]])).diagonal()
    across = _cells(points=_toward(1, -1), widths=[[0, width]]).diagonal()
    assert (diagonal != ".").sum() == 25
    assert abs((across != ".").sum() * np.sqrt(2) - width) <= np.sqrt(2)


def test_widths_follow_the_axis_and_never_go_past_what_was_written() -> None:
    stops = [[0, 3], [0.4, 3], [0.6, 9], [1, 9]]
    cells = _cells(points=[[2, 20], [38, 20]], widths=stops)
    measured = (cells != ".").sum(axis=0)[2:39]
    assert measured[0] == 3
    assert measured[-1] == 9
    assert measured.min() == 3
    assert measured.max() == 9
    assert np.all(np.diff(measured) >= 0)
    straight = (_cells(points=[[2, 20], [38, 20]], widths=stops, smooth=False) != ".").sum(axis=0)
    assert straight[20] in {5, 7}


# --- CA3 -------------------------------------------------------------------------------------
def test_a_curved_axis_gives_one_piece_without_holes() -> None:
    horn = _cells(
        points=[[6, 34], [10, 14], [32, 6]], widths=[[0, 9], [1, 1]], outline="k", section="ab"
    )
    shape = horn != "."
    assert ndimage.label(shape, structure=EIGHT)[1] == 1
    np.testing.assert_array_equal(ndimage.binary_fill_holes(shape), shape)
    for x, y in ((6, 34), (10, 14), (32, 6)):
        assert shape[y, x]
    corner = _cells(points=[[6, 34], [10, 14], [32, 6]], widths=[[0, 9], [1, 1]], smooth=False)
    assert not np.array_equal(corner != ".", shape)


# --- CA4 -------------------------------------------------------------------------------------
@pytest.mark.parametrize("dx", [-1, 0, 1])
@pytest.mark.parametrize("dy", [-1, 0, 1])
def test_light_comes_from_the_top_left(dx: int, dy: int) -> None:
    if dx == dy == 0:
        return
    cells = _cells(points=_toward(dx, dy), widths=[[0, 7]], outline="lk")
    lit, dark = (np.argwhere(cells == tone).mean(axis=0) for tone in "ac")
    towards_light = (dark - lit).sum()
    if dx == dy:  # the axis points at the light: the upper side is the lit one
        assert lit[0] < dark[0]
    else:
        assert towards_light > 0
    edges = [np.argwhere(cells == tone).mean(axis=0).sum() for tone in "lk"]
    assert edges[0] < edges[1]


def test_the_outline_is_one_pixel_and_goes_all_around() -> None:
    shape = {"points": _toward(1, 0, 8), "widths": [[0, 7]], "cap": "round"}
    cells = _cells(**shape, outline="k")
    filled = _cells(**shape) != "."
    np.testing.assert_array_equal(cells != ".", filled)
    np.testing.assert_array_equal(cells == "k", filled & ~ndimage.binary_erosion(filled))


def test_a_thin_line_keeps_its_tone() -> None:
    cells = _cells(points=_toward(1, 0), widths=[[0, 1], [0.5, 1], [0.8, 7], [1, 7]], outline="k")
    assert cells[CENTER, CENTER - 10] == "b"
    assert "k" in cells[:, CENTER + 10]
    handle = _cells(points=_toward(1, -1), widths=[[0, 2]], outline="k", section="b")
    assert "".join(handle[:, CENTER]).strip(".") == "kbk"


def test_the_canvas_cuts_the_shape_without_an_edge() -> None:
    cells = _cells(9, points=[[-4, 4], [12, 4]], widths=[[0, 5]], outline="k", section="b")
    assert ["".join(row) for row in cells[2:7]] == ["k" * 9, "b" * 9, "b" * 9, "b" * 9, "k" * 9]


# --- CA5 -------------------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("bad", "message"),
    [
        ({"points": [[1, 1]]}, "at least 2"),
        ({"points": [[1, 1], [1, 1]]}, "needs a direction"),
        ({"widths": [[0.5, 2], [0.2, 3]]}, "must go up"),
        ({"widths": [[0, 2], [2, 3]]}, "less than or equal to 1"),
        ({"widths": [[0, -1]]}, "greater than or equal to 0"),
        ({"widths": [[0, 0], [1, 0]]}, "would be empty"),
        ({"outline": "abc"}, "at most 2"),
        ({"section": ""}, "at least 1"),
    ],
)
def test_mistakes_say_what_to_correct(bad: dict[str, Any], message: str) -> None:
    good = {"points": [[1, 1], [9, 9]], "widths": [[0, 3]], "section": "ab"}
    with pytest.raises(ValidationError, match=message):
        Taper.model_validate(good | bad)


def test_an_unknown_character_is_located() -> None:
    shape = {"type": "taper", "points": [[1, 1], [9, 9]], "widths": [[0, 3]], "section": "ab"}
    data = {"legend": {"a": "#102030", "b": "#203040"}, "layers": [{"shape": shape}]}
    ComposeSpec.model_validate(data)
    shape["outline"] = "az"
    with pytest.raises(ValidationError, match="'z' at 'outline', character 1"):
        ComposeSpec.model_validate(data)
