"""Entity textures in the domain (SPEC-017): CA2 and the recolor area."""

from typing import Any

import pytest
from pydantic import ValidationError

from texture_gen.domain.spec import TextureSpec
from texture_gen.domain.types import Mode, TextureKind
from texture_gen.domain.vanilla import RecolorSpec


def _entity(**vanilla: Any) -> dict[str, Any]:
    return {
        "name": "ruby_zombie",
        "kind": "entity",
        "mode": "vanilla",
        "vanilla": {"texture": "entity/zombie/zombie", "recolor": [{"to": "#d01c3a"}], **vanilla},
    }


def test_entity_kind_exists() -> None:
    assert TextureKind("entity") is TextureKind.ENTITY


def test_entity_in_vanilla_mode_is_valid() -> None:
    spec = TextureSpec.model_validate(_entity())
    assert spec.kind is TextureKind.ENTITY
    assert spec.mode is Mode.VANILLA
    assert spec.vanilla is not None
    assert spec.vanilla.texture == "entity/zombie/zombie"


def test_entity_names_can_be_nested() -> None:
    spec = TextureSpec.model_validate(_entity(texture="entity/cow/cow_cold"))
    assert spec.vanilla is not None


@pytest.mark.parametrize("mode", ["describe", "reference"])
def test_entity_only_in_vanilla_mode(mode: str) -> None:
    data: dict[str, Any] = {"name": "mob", "kind": "entity", "mode": mode}
    if mode == "reference":
        data["reference"] = {"path": "refs/mob.png"}
    with pytest.raises(ValidationError, match=r"entit.*mode='vanilla'"):
        TextureSpec.model_validate(data)


def test_entity_texture_needs_entity_kind() -> None:
    data = _entity()
    data["kind"] = "item"
    with pytest.raises(ValidationError, match=r"kind='entity'"):
        TextureSpec.model_validate(data)


def test_entity_kind_needs_entity_texture() -> None:
    with pytest.raises(ValidationError, match=r"'entity/"):
        TextureSpec.model_validate(_entity(texture="block/stone"))


def test_entity_base_must_be_an_entity_texture() -> None:
    with pytest.raises(ValidationError, match=r"'base'"):
        TextureSpec.model_validate(_entity(base="block/stone"))


def test_block_and_item_specs_keep_working() -> None:
    spec = TextureSpec.model_validate(
        {
            "name": "ruby_ore",
            "kind": "block",
            "mode": "vanilla",
            "vanilla": {
                "texture": "block/diamond_ore",
                "base": "block/stone",
                "recolor": [{"to": "#d01c3a"}],
            },
        }
    )
    assert spec.kind is TextureKind.BLOCK


def test_recolor_area_is_optional() -> None:
    assert RecolorSpec.model_validate({"to": "#d01c3a"}).area is None
    rule = RecolorSpec.model_validate({"to": "#d01c3a", "area": [0, 16, 24, 16]})
    assert rule.area == (0, 16, 24, 16)


@pytest.mark.parametrize("area", [[-1, 0, 4, 4], [0, 0, 0, 4], [0, 0, 4, 0], [0, 0, 4]])
def test_recolor_area_rejects_bad_rectangles(area: list[int]) -> None:
    with pytest.raises(ValidationError):
        RecolorSpec.model_validate({"to": "#d01c3a", "area": area})
