"""SPEC-018 CA1: the compose spec and its validation errors."""

import copy
from typing import Any

import pytest
from pydantic import ValidationError

from helpers.compose import GEM_ITEM, STONE_BLOCK, compose_spec
from texture_gen.domain.compose import ComposeSpec, Ellipse, Fill, LayerSpec, Line, Rect
from texture_gen.domain.spec import TextureSpec
from texture_gen.domain.types import Mode


def _with(data: dict[str, Any], path: tuple[str | int, ...], value: Any) -> dict[str, Any]:
    out = copy.deepcopy(data)
    node: Any = out
    for key in path[:-1]:
        node = node[key]
    node[path[-1]] = value
    return out


def test_item_and_block_specs_parse() -> None:
    item = compose_spec(GEM_ITEM)
    block = compose_spec(STONE_BLOCK)
    assert item.mode is Mode.COMPOSE
    assert item.compose is not None
    assert isinstance(item.compose.layers[0].shape, Ellipse)
    assert block.compose is not None
    assert isinstance(block.compose.layers[0].shape, Fill)
    assert isinstance(block.compose.layers[1].shape, Rect)
    assert block.compose.materials["stone"].pattern == "vanilla:block/stone"


def test_defaults() -> None:
    layer = LayerSpec(material="ruby")
    assert isinstance(layer.shape, Fill)
    assert (layer.shading, layer.mirror, layer.erase) == ("flat", "none", False)
    spec = compose_spec(GEM_ITEM)
    assert spec.compose is not None
    material = spec.compose.materials["ruby"]
    assert (material.pattern, material.pattern_strength, material.contrast) == ("flat", 1.0, 1.0)


def test_line_width_defaults_to_one() -> None:
    line = Line(points=((0, 0), (4, 4)))
    assert line.width == 1


def test_compose_requires_its_mode() -> None:
    with pytest.raises(ValidationError, match="mode='compose' requires 'compose'"):
        TextureSpec.model_validate(_with(GEM_ITEM, ("compose",), None))
    with pytest.raises(ValidationError, match="'compose' is only used with mode='compose'"):
        TextureSpec.model_validate(
            _with(STONE_BLOCK, ("mode",), "describe") | {"faces": {"all": {"generator": "stone"}}}
        )


def test_unknown_material_lists_the_valid_ones() -> None:
    data = _with(GEM_ITEM, ("compose", "layers", 1, "material"), "gold")
    with pytest.raises(ValidationError, match=r"layers\[1\].*'gold'.*'ruby', 'shine'"):
        compose_spec(data)


def test_layer_needs_a_material_unless_it_erases() -> None:
    with pytest.raises(ValidationError, match=r"layers\[0\] needs 'material'"):
        ComposeSpec.model_validate(
            {"materials": {"a": {"color": "#808080"}}, "layers": [{"shape": {"type": "fill"}}]}
        )
    with pytest.raises(ValidationError, match="erase"):
        ComposeSpec.model_validate(
            {"materials": {"a": {"color": "#808080"}}, "layers": [{"material": "a", "erase": True}]}
        )
    ok = ComposeSpec.model_validate(
        {"materials": {"a": {"color": "#808080"}}, "layers": [{"material": "a"}, {"erase": True}]}
    )
    assert ok.layers[1].erase


@pytest.mark.parametrize(
    "pattern", ["wood", "vanilla:", "vanilla:entity/zombie/zombie", "vanilla:Block/Stone"]
)
def test_bad_pattern_is_rejected(pattern: str) -> None:
    with pytest.raises(ValidationError, match="pattern"):
        compose_spec(_with(STONE_BLOCK, ("compose", "materials", "stone", "pattern"), pattern))


@pytest.mark.parametrize(
    ("shape", "match"),
    [
        ({"type": "polygon", "points": [[0, 0], [4, 4]]}, "at least 3"),
        ({"type": "line", "points": [[0, 0]]}, "at least 2"),
        ({"type": "rect", "x": 0, "y": 0, "width": 0, "height": 4}, "greater than 0"),
        ({"type": "star"}, "type"),
    ],
)
def test_bad_shapes_are_rejected(shape: dict[str, Any], match: str) -> None:
    with pytest.raises(ValidationError, match=match):
        compose_spec(_with(GEM_ITEM, ("compose", "layers", 0, "shape"), shape))


def test_material_names_are_snake_case() -> None:
    data = _with(GEM_ITEM, ("compose", "materials"), {"Ruby": {"color": "#b3283a"}})
    data = _with(data, ("compose", "layers"), [{"material": "Ruby"}])
    with pytest.raises(ValidationError, match="materials"):
        compose_spec(data)


def test_entities_need_a_model() -> None:
    """SPEC-020: kind='entity' + compose works only with compose.model."""
    with pytest.raises(ValidationError, match=r"compose\.model"):
        compose_spec(GEM_ITEM, kind="entity")


def test_schema_documents_the_new_models() -> None:
    schema = TextureSpec.json_schema()
    for name in ("ComposeSpec", "MaterialSpec", "LayerSpec", "Rect", "Ellipse", "Polygon"):
        assert schema["$defs"][name].get("description"), name
