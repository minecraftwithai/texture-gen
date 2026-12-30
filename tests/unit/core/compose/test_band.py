"""SPEC-023 CA1-CA4: a cross-section carried along an axis."""

from typing import Any

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from pydantic import ValidationError

from texture_gen.core.compose import compose, drawing_cells
from texture_gen.core.model import resolve_model
from texture_gen.domain.compose import Band, ComposeSpec
from texture_gen.domain.spec import TextureSpec
from texture_gen.pipeline import resolve_spec

LEGEND = {"a": "#102030", "b": "#405060", "c": "#708090", "d": "#a0b0c0"}


def _cells(size: int = 12, mirror: str = "none", **band: Any) -> list[str]:
    cells = drawing_cells(Band.model_validate(band), size, size, mirror)
    return ["".join(row) for row in cells]


def _spec(**band: Any) -> ComposeSpec:
    layer = {"shape": {"type": "band", **band}}
    return ComposeSpec.model_validate({"legend": LEGEND, "layers": [layer]})


@pytest.mark.parametrize("ends", [((2, 5), (8, 5)), ((8, 5), (2, 5))])
def test_a_horizontal_band_reads_top_to_bottom(ends: tuple[Any, Any]) -> None:
    rows = _cells(start=ends[0], end=ends[1], sections=["abc"])
    assert rows[4:7] == ["..aaaaaaa...", "..bbbbbbb...", "..ccccccc..."]
    assert set("".join(rows[:4] + rows[7:])) == {"."}


def test_a_vertical_band_reads_left_to_right() -> None:
    rows = _cells(start=(5, 9), end=(5, 3), sections=["abc"])
    assert rows[3:10] == ["....abc....."] * 7


@pytest.mark.parametrize("ends", [((0, 11), (11, 0)), ((11, 0), (0, 11))])
def test_a_diagonal_has_the_whole_section_in_every_column(ends: tuple[Any, Any]) -> None:
    rows = _cells(start=ends[0], end=ends[1], sections=["abcdc"])
    for x in range(3, 9):
        assert "".join(row[x] for row in rows).strip(".") == "abcdc"
        assert rows[11 - x][x] == "c"


def test_an_even_section_shares_the_axis() -> None:
    rows = _cells(start=(0, 5), end=(11, 5), sections=["abcd"])
    assert "".join(row[4] for row in rows) == "...abcd....."


def test_sections_cycle_from_the_start() -> None:
    rows = _cells(start=(1, 5), end=(6, 5), sections=["a", "b", "c"])
    assert rows[5] == ".abcabc....."
    rows = _cells(start=(6, 5), end=(1, 5), sections=["a", "b", "c"])
    assert rows[5] == ".cbacba....."


def test_the_tip_narrows_and_keeps_the_edges() -> None:
    rows = _cells(start=(0, 5), end=(11, 5), sections=["abcba"], tip=5)
    columns = ["".join(row[x] for row in rows).strip(".") for x in range(12)]
    widths = [len(column) for column in columns]
    assert columns[0] == "abcba"
    assert widths == sorted(widths, reverse=True)
    assert widths[-1] == 1
    assert all(column[0] == "a" == column[-1] for column in columns)


def test_dots_are_holes_and_the_canvas_clips() -> None:
    rows = _cells(start=(8, 5), end=(30, 5), sections=["a.c"])
    assert rows[4:7] == ["........aaaa", "............", "........cccc"]


def test_mirror() -> None:
    rows = _cells(start=(0, 2), end=(3, 2), sections=["a"], mirror="x")
    assert rows[2] == "aaaa....aaaa"


@settings(max_examples=60, deadline=None)
@given(
    st.tuples(st.integers(0, 31), st.integers(0, 31)),
    st.tuples(st.integers(0, 31), st.integers(0, 31)),
    st.integers(0, 12),
    st.text("abcd", min_size=1, max_size=9),
)
def test_any_axis_paints_only_the_section(
    start: tuple[int, int], end: tuple[int, int], tip: int, section: str
) -> None:
    if start == end:
        return
    band = Band(start=start, end=end, sections=(section,), tip=tip)
    cells = drawing_cells(band, 32, 32)
    assert set(cells.ravel()) <= {*section, "."}
    assert cells[start[1], start[0]] != "."
    np.testing.assert_array_equal(cells, drawing_cells(band, 32, 32))


@pytest.mark.parametrize(
    ("band", "match"),
    [
        ({"start": [1, 1], "end": [1, 1], "sections": ["a"]}, "'start' and 'end'"),
        ({"start": [1, 1], "end": [5, 1], "sections": ["ab", "abc", "ab"]}, r"sections\[1\] has 3"),
        ({"start": [1, 1], "end": [5, 1], "sections": [""]}, "empty"),
        ({"start": [1, 1], "end": [5, 1], "sections": ["ab", "az"]}, "'z'.*section 1, character 1"),
    ],
)
def test_mistakes_are_clear(band: dict[str, Any], match: str) -> None:
    with pytest.raises(ValidationError, match=match):
        _spec(**band)


def test_a_band_takes_no_material() -> None:
    layer = {
        "shape": {"type": "band", "start": [0, 0], "end": [5, 5], "sections": ["a"]},
        "material": "stone",
    }
    with pytest.raises(ValidationError, match="'band' layer takes its colors from 'legend'"):
        ComposeSpec.model_validate({"legend": LEGEND, "layers": [layer]})


def test_a_band_is_a_drawing_kept_as_written() -> None:
    drawing = _spec(start=[0, 15], end=[15, 0], sections=["abc"])
    assert drawing.is_drawn
    spec = TextureSpec(name="rod", kind="item", mode="compose", compose=drawing)  # type: ignore[arg-type]
    post = resolve_spec(spec).post
    assert (post.outline, post.remove_orphans, post.tiling) == ("none", False, "none")


def test_a_band_can_erase_and_paint_a_face_of_a_mob() -> None:
    band = {"type": "band", "start": [0, 3], "end": [7, 3], "sections": ["ab"]}
    spec = ComposeSpec.model_validate(
        {
            "model": "creeper",
            "legend": LEGEND,
            "layers": [
                {"part": "head", "face": "front", "shape": band},
                {"part": "head", "face": "front", "shape": band | {"end": [3, 3]}, "erase": True},
            ],
        }
    )
    img = compose(spec, 32, 64, seed=0, vanilla={}, model=resolve_model("creeper"))
    assert int((img[..., 3] > 0).sum()) == 4 * 2  # the front face is 8 wide; half was erased
