"""SPEC-020 CA3: entity compose specs."""

import pytest
from pydantic import ValidationError

from helpers.entity import frost_creeper
from texture_gen.domain.compose import LayerSpec
from texture_gen.domain.model import ModelSpec, PartFace, PartSpec
from texture_gen.domain.spec import TextureSpec


def test_entity_compose_is_valid() -> None:
    spec = TextureSpec.model_validate(frost_creeper())
    assert spec.compose is not None
    assert spec.compose.model == "creeper"
    assert spec.compose.materials["glow"].emissive
    assert spec.compose.layers[-1].face is PartFace.FRONT


def test_entity_needs_a_model() -> None:
    data = frost_creeper()
    del data["compose"]["model"]
    data["compose"]["layers"] = [{"material": "ice"}]
    with pytest.raises(ValidationError, match=r"compose\.model.*iron_golem"):
        TextureSpec.model_validate(data)


def test_model_only_for_entities() -> None:
    data = frost_creeper(kind="item")
    data["compose"]["layers"] = [{"material": "ice"}]
    with pytest.raises(ValidationError, match="only used with kind='entity'"):
        TextureSpec.model_validate(data)


def test_entities_take_no_describe_mode() -> None:
    with pytest.raises(ValidationError, match=r"mode='compose' with compose\.model"):
        TextureSpec.model_validate({"name": "x", "kind": "entity", "mode": "describe"})


def test_parts_need_a_model() -> None:
    data = frost_creeper(kind="item")
    del data["compose"]["model"]
    with pytest.raises(ValidationError, match=r"layers\[0\] paints part 'head'.*model"):
        TextureSpec.model_validate(data)


def test_face_and_cube_need_a_part() -> None:
    with pytest.raises(ValidationError, match="set 'part'"):
        LayerSpec(material="a", face=PartFace.FRONT)
    with pytest.raises(ValidationError, match="set 'part'"):
        LayerSpec(material="a", cube=0)
    with pytest.raises(ValidationError):
        LayerSpec.model_validate({"material": "a", "part": "head", "face": "north"})


def test_model_part_lookup_lists_the_parts() -> None:
    model = ModelSpec.model_validate(
        {
            "texture_width": 16,
            "texture_height": 16,
            "parts": [
                {"name": "head", "cubes": [{"origin": [0, 0, 0], "size": [2, 2, 2], "uv": [0, 0]}]}
            ],
        }
    )
    assert model.part("head").name == "head"
    with pytest.raises(KeyError, match="use one of head"):
        model.part("tail")


def test_repeated_part_names_are_refused() -> None:
    part = {"name": "head", "cubes": [{"origin": [0, 0, 0], "size": [2, 2, 2], "uv": [0, 0]}]}
    with pytest.raises(ValidationError, match="repeated: head"):
        ModelSpec.model_validate({"texture_width": 16, "texture_height": 16, "parts": [part, part]})
    assert PartSpec.model_validate(part).overlay is False
