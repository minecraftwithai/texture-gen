"""Edits that keep the pixels, and sprites turned into grids (SPEC-025: CA4, CA5)."""

import math
from collections import Counter

import numpy as np
import pytest

from helpers.sprite import club
from texture_gen.core.sprite import CHARACTERS, edited_cells, expand_sprites, straighten
from texture_gen.core.sprite import sprite_cells as cells_of
from texture_gen.domain.color import Color
from texture_gen.domain.compose import ComposeSpec, Grid
from texture_gen.domain.sprite import Sprite, SpriteShape
from texture_gen.errors import SpecError

SMALL = Sprite.model_validate(
    {
        "name": "small",
        "rows": ["ab.", "a.c"],
        "legend": {"a": "#111111", "b": "#222222", "c": "#333333"},
    }
)


def _angle(cells: np.ndarray) -> float:
    ys, xs = np.nonzero(cells != ".")
    _, vectors = np.linalg.eigh(np.cov(np.stack([xs, -ys])))
    return math.degrees(math.atan2(vectors[1, 1], vectors[0, 1])) % 180


def _rows(**edit: object) -> list[str]:
    shape = SpriteShape.model_validate({"name": "small", **edit})
    return ["".join(row) for row in edited_cells(SMALL, shape)]


@pytest.mark.parametrize(
    ("edit", "rows"),
    [
        ({}, ["ab.", "a.c"]),
        ({"flip": "x"}, [".ba", "c.a"]),
        ({"flip": "y"}, ["a.c", "ab."]),
        ({"rotate": 90}, ["aa", ".b", "c."]),
        ({"rotate": 180}, ["c.a", ".ba"]),
        ({"box": [1, 0, 2, 2]}, ["b.", ".c"]),
        ({"box": [0, 0, 2, 1], "flip": "x", "rotate": 90}, ["b", "a"]),
    ],
)
def test_edits(edit: dict[str, object], rows: list[str]) -> None:
    assert _rows(**edit) == rows


@pytest.mark.parametrize("rise", [0.6, 0.8, 1.0, 1.25, 1.6])
@pytest.mark.parametrize("flipped", [False, True])
def test_straighten_reaches_45_degrees(rise: float, *, flipped: bool) -> None:
    cells = cells_of(club(rise=rise))
    cells = cells[:, ::-1] if flipped else cells
    out = straighten(cells)
    assert abs(_angle(out) - (135 if flipped else 45)) <= 2
    before, after = (Counter(c[c != "."].tolist()) for c in (cells, out))
    assert before == after


def test_straighten_needs_a_slanted_shape() -> None:
    for cells in (np.full((8, 8), "a"), np.full((3, 12), "a"), np.array([["a"]])):
        with pytest.raises(SpecError, match="straighten"):
            straighten(cells)


@pytest.mark.parametrize(
    ("edit", "message"),
    [({"box": [2, 0, 2, 1]}, "outside"), ({"box": [2, 0, 1, 1]}, "empty")],
)
def test_bad_box(edit: dict[str, object], message: str) -> None:
    with pytest.raises(SpecError, match=message):
        _rows(**edit)


def _expand(compose: dict[str, object], size: int = 16) -> ComposeSpec:
    return expand_sprites(ComposeSpec.model_validate(compose), (size, size), lambda _: SMALL)


def _grid(compose: ComposeSpec, index: int = 0) -> Grid:
    shape = compose.layers[index].shape
    assert isinstance(shape, Grid)
    return shape


def test_sprite_becomes_a_centered_grid_with_its_colors() -> None:
    out = _expand({"layers": [{"shape": {"type": "sprite", "name": "small"}}]})
    grid = _grid(out)
    assert (grid.x, grid.y, grid.rows) == (6, 7, ("ab.", "a.c"))
    assert out.legend == SMALL.legend
    ComposeSpec.model_validate(out.model_dump())


def test_position_and_new_colors() -> None:
    shape = {"type": "sprite", "name": "small", "x": 1, "y": 2, "colors": {"a": "#ff0000"}}
    out = _expand({"layers": [{"shape": shape}]})
    assert (_grid(out).x, _grid(out).y) == (1, 2)
    assert out.legend["a"] == Color("#ff0000")


def test_legend_clash_takes_a_free_character() -> None:
    out = _expand(
        {
            "legend": {"a": "#abcdef", "z": "#222222"},
            "layers": [
                {"shape": {"type": "grid", "rows": ["a"]}},
                {"shape": {"type": "sprite", "name": "small"}},
            ],
        }
    )
    rows = _grid(out, 1).rows
    assert out.legend["a"] == Color("#abcdef")
    assert out.legend[rows[0][0]] == Color("#111111")
    assert rows[0][1] == "z"  # the same color keeps the character it had


def test_unknown_color_key_names_the_layer() -> None:
    shape = {"type": "sprite", "name": "small", "colors": {"q": "#ff0000"}}
    with pytest.raises(SpecError, match=r"layers\[0\].*'q'"):
        _expand({"layers": [{"shape": shape}]})


def test_legend_can_run_out() -> None:
    legend = {char: f"#{index:06x}" for index, char in enumerate(CHARACTERS)}
    with pytest.raises(SpecError, match="too many colors"):
        _expand({"legend": legend, "layers": [{"shape": {"type": "sprite", "name": "small"}}]})


def test_spec_without_sprites_is_untouched() -> None:
    compose = ComposeSpec.model_validate(
        {"legend": {"a": "#abcdef"}, "layers": [{"shape": {"type": "grid", "rows": ["a"]}}]}
    )
    assert expand_sprites(compose, (16, 16), lambda _: SMALL) is compose


def test_faces_are_expanded_too() -> None:
    layer = [{"shape": {"type": "sprite", "name": "small"}}]
    out = _expand({"faces": {"top": layer, "side": layer}})
    assert all(isinstance(layers[0].shape, Grid) for layers in out.faces.values())


@pytest.mark.parametrize("extra", [{"material": "stone"}, {"shading": "bevel"}])
def test_sprite_layer_takes_no_material_or_shading(extra: dict[str, str]) -> None:
    with pytest.raises(ValueError, match="sprite"):
        ComposeSpec.model_validate(
            {
                "materials": {"stone": {"color": "#777777"}},
                "layers": [{"shape": {"type": "sprite", "name": "small"}, **extra}],
            }
        )
