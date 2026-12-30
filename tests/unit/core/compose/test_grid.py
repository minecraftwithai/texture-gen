"""SPEC-022 CA1-CA4: painting grids, exact colors, legend materials, mirror and erase."""

import string
from typing import Any

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from helpers.vanilla import fake_stone
from texture_gen.core.compose import compose, compose_palette, material_ramp, resolve_references
from texture_gen.domain.color import Color
from texture_gen.domain.compose import ComposeSpec, MaterialSpec
from texture_gen.domain.types import RGBAImage
from texture_gen.errors import SpecError

RED, BLUE = (200, 16, 32, 255), (16, 32, 200, 255)
LEGEND = {"r": "#c81020", "b": "#1020c8"}


def _spec(layers: list[dict[str, Any]], **fields: Any) -> ComposeSpec:
    return ComposeSpec.model_validate({"legend": LEGEND, "layers": layers, **fields})


def _grid(rows: list[str], x: int = 0, y: int = 0, **layer: Any) -> dict[str, Any]:
    return {"shape": {"type": "grid", "rows": rows, "x": x, "y": y}, **layer}


def _paint(spec: ComposeSpec, size: int = 4) -> RGBAImage:
    return compose(spec, size, size, seed=0, vanilla={"block/stone": fake_stone()})


_COLORS = st.integers(0, 0xFFFFFF).map(lambda v: f"#{v:06x}")


@settings(max_examples=40, deadline=None)
@given(data=st.data(), size=st.sampled_from([16, 32, 64]))
def test_any_grid_comes_out_exactly_as_written(data: st.DataObject, size: int) -> None:
    """CA1."""
    keys = string.ascii_letters[: data.draw(st.integers(1, 12))]
    legend = {key: data.draw(_COLORS) for key in keys}
    seed = data.draw(st.integers(0, 2**16))
    cells = np.random.default_rng(seed).choice([*keys, "."], size=(size, size))
    cells[0, 0] = keys[0]
    spec = ComposeSpec.model_validate(
        {"legend": legend, "layers": [_grid(["".join(row) for row in cells])]}
    )
    img = _paint(spec, size)
    for key, color in legend.items():
        assert (img[cells == key] == Color(color).rgba).all()
    assert (img[cells == "."] == 0).all()


def test_dots_show_the_layers_below() -> None:
    img = _paint(_spec([_grid(["rrrr"] * 4), _grid(["b.", ".b"], x=1, y=1)]))
    assert tuple(img[1, 1]) == BLUE
    assert tuple(img[1, 2]) == RED
    assert tuple(img[2, 2]) == BLUE


def test_grids_and_shapes_mix_in_layer_order() -> None:
    rect = {"shape": {"type": "rect", "x": 0, "y": 0, "width": 2, "height": 1}, "material": "m"}
    materials = {"m": {"color": "#00ff00", "shades": 1}}
    img = _paint(_spec([_grid(["rrrr"] * 4), rect, _grid(["b"])], materials=materials))
    assert [tuple(px) for px in img[0, :3]] == [BLUE, (0, 255, 0, 255), RED]


def test_a_legend_character_can_be_a_vanilla_material() -> None:
    materials = {"stone": {"color": "#808080", "pattern": "vanilla:block/stone"}}
    whole = _paint(_spec([{"material": "stone"}], materials=materials), 16)
    rows = ["s" * 16 for _ in range(15)] + ["r" * 16]
    mixed = _spec([_grid(rows)], legend=LEGEND | {"s": "stone"}, materials=materials)
    img = _paint(mixed, 16)
    assert np.array_equal(img[:15], whole[:15])
    assert (img[15] == RED).all()


def test_mirror_keeps_the_original_where_both_meet() -> None:
    img = _paint(_spec([_grid(["rb..", "rrb."], mirror="x")]))
    assert [tuple(px) for px in img[0]] == [RED, BLUE, BLUE, RED]
    assert [tuple(px) for px in img[1]] == [RED, RED, BLUE, RED]
    down = _paint(_spec([_grid(["rrrr"], mirror="y")]))
    assert (down[3] == RED).all()
    assert (down[1:3, :, 3] == 0).all()


def test_an_erasing_grid_clears_its_characters() -> None:
    img = _paint(_spec([_grid(["rrrr"] * 4), _grid(["x.x"], erase=True)]))
    assert (img[0, :, 3] > 0).tolist() == [False, True, False, True]


@pytest.mark.parametrize(("x", "y"), [(1, 0), (0, 1), (-1, 0), (0, -1)])
def test_a_grid_that_does_not_fit_is_an_error(x: int, y: int) -> None:
    with pytest.raises(SpecError, match=r"layers\[1\].*4x4.*canvas \(4x4\)"):
        _paint(_spec([_grid(["r"]), _grid(["rrrr"] * 4, x=x, y=y)]))


def test_an_empty_grid_is_an_error() -> None:
    with pytest.raises(SpecError, match=r"layers\[0\].*no pixel"):
        _paint(_spec([_grid(["...."])]))


@pytest.mark.parametrize("color", ["#ffc4c4", "#ffffff", "#000000"])
def test_one_shade_is_the_exact_color(color: str) -> None:
    """CA4: no ramp, so very light colors are kept."""
    material = {"color": color, "shades": 1, "pattern": "noise"}
    assert material_ramp(MaterialSpec.model_validate(material)) == (Color(color),)
    spec = ComposeSpec.model_validate({"materials": {"m": material}, "layers": [{"material": "m"}]})
    assert (_paint(spec) == Color(color).rgba).all()


def test_palette_has_the_ramps_and_the_legend_colors() -> None:
    spec = _spec(
        [_grid(["rb"])],
        legend=LEGEND | {"x": "#c81020", "m": "ruby"},
        materials={"ruby": {"color": "#b3283a", "shades": 3}},
    )
    palette = compose_palette(spec)
    assert [len(ramp) for ramp in palette.ramps] == [3, 1, 1]
    assert {Color("#c81020"), Color("#1020c8")} <= set(palette.colors)


def test_reference_colors_in_the_legend_are_resolved() -> None:
    spec = _spec([_grid(["r"])], legend={"r": "ref:1"}, reference={"path": "a.png"})
    colors = (Color("#111111"), Color("#c81020"))
    assert tuple(_paint(resolve_references(spec, colors))[0, 0]) == RED
    with pytest.raises(SpecError, match=r"legend 'r'.*ref:1.*1 group"):
        resolve_references(spec, colors[:1])
