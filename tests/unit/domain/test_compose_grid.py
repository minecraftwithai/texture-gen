"""SPEC-022 CA2 and CA3: grid layers and the legend, and their validation errors."""

from typing import Any

import pytest
from pydantic import ValidationError

from helpers.grid import GRID_GEM
from texture_gen.domain.color import Color
from texture_gen.domain.compose import ComposeSpec, Grid, LayerSpec, MaterialSpec
from texture_gen.domain.spec import TextureSpec


def _compose(rows: list[str], legend: dict[str, Any] | None = None, **fields: Any) -> ComposeSpec:
    return ComposeSpec.model_validate(
        {
            "legend": {"a": "#102030"} if legend is None else legend,
            "layers": [{"shape": {"type": "grid", "rows": rows}}],
            **fields,
        }
    )


def test_grid_spec_parses_without_materials() -> None:
    spec = TextureSpec.model_validate(GRID_GEM)
    assert spec.compose is not None
    assert spec.compose.materials == {}
    assert spec.compose.legend["w"] == Color("#ffc4c4")
    shape = spec.compose.layers[0].shape
    assert isinstance(shape, Grid)
    assert (shape.x, shape.y, shape.width, shape.height) == (4, 4, 8, 8)
    assert TextureSpec.model_validate_json(spec.model_dump_json()) == spec


def test_every_row_with_a_wrong_width_is_listed() -> None:
    with pytest.raises(ValidationError) as exc:
        _compose(["aaaa", "aaa", "aaaa", "aaaaa"])
    message = str(exc.value)
    assert "rows[1] has 3 characters" in message
    assert "rows[3] has 5 characters" in message
    assert "expected 4" in message


@pytest.mark.parametrize("rows", [[], [""], ["", ""]])
def test_a_grid_needs_pixels(rows: list[str]) -> None:
    with pytest.raises(ValidationError, match="rows"):
        _compose(rows)


def test_unknown_character_says_where_and_what_is_valid() -> None:
    with pytest.raises(ValidationError, match=r"layers\[0\].*'z' at row 1, column 2.*'a'"):
        _compose(["aaaa", "aaza"])


def test_an_erasing_grid_needs_no_legend() -> None:
    spec = ComposeSpec.model_validate(
        {
            "materials": {"stone": {"color": "#808080"}},
            "layers": [
                {"material": "stone"},
                {"shape": {"type": "grid", "rows": ["x."]}, "erase": True},
            ],
        }
    )
    assert spec.layers[1].erase


@pytest.mark.parametrize(
    ("layer", "match"),
    [
        ({"material": "a"}, "takes its colors from 'legend'"),
        ({"shading": "bevel"}, "'shading'"),
    ],
)
def test_a_grid_layer_takes_no_material_or_shading(layer: dict[str, Any], match: str) -> None:
    with pytest.raises(ValidationError, match=match):
        LayerSpec.model_validate({"shape": {"type": "grid", "rows": ["a"]}, **layer})


@pytest.mark.parametrize("key", [".", " ", "ab", "", "é", "\n"])
def test_bad_legend_keys(key: str) -> None:
    with pytest.raises(ValidationError, match="legend"):
        _compose(["a"], {"a": "#102030", key: "#ffffff"})


@pytest.mark.parametrize("value", ["#12", "Ruby", "vanilla:block/stone", "ref:x", 3])
def test_bad_legend_values_list_the_options(value: object) -> None:
    with pytest.raises(ValidationError, match="'#RRGGBB', 'ref:N' or the name of a material"):
        _compose(["a"], {"a": value})


def test_legend_colors_may_be_see_through_but_not_empty() -> None:
    assert _compose(["a"], {"a": "#10203080"}).legend["a"] == Color("#10203080")
    with pytest.raises(ValidationError, match="fully transparent"):
        _compose(["a"], {"a": "#10203000"})


def test_legend_material_must_exist() -> None:
    with pytest.raises(ValidationError, match=r"legend 'a'.*'gold'.*'ruby'"):
        _compose(["a"], {"a": "gold"}, materials={"ruby": {"color": "#b3283a"}})
    ok = _compose(["a"], {"a": "ruby"}, materials={"ruby": {"color": "#b3283a"}})
    assert ok.legend["a"] == "ruby"


def test_legend_reference_colors_need_an_image() -> None:
    with pytest.raises(ValidationError, match=r"legend 'a'.*'ref:0'.*'reference'"):
        _compose(["a"], {"a": "ref:0"})
    assert _compose(["a"], {"a": "ref:0"}, reference={"path": "a.png"}).legend["a"] == "ref:0"


def test_something_to_paint_with_is_required() -> None:
    with pytest.raises(ValidationError, match="materials"):
        ComposeSpec.model_validate({"layers": [{"erase": True}]})


def test_one_shade_is_allowed() -> None:
    assert MaterialSpec.model_validate({"color": "#102030", "shades": 1}).shades == 1
    with pytest.raises(ValidationError, match="shades"):
        MaterialSpec.model_validate({"color": "#102030", "shades": 0})
