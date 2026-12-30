"""SPEC-022 CA6: a drawing per block face, and its validation errors."""

import copy
from typing import Any

import pytest
from pydantic import ValidationError

from helpers.grid import GRID_GEM, grass_block
from texture_gen.domain.spec import TextureSpec
from texture_gen.domain.types import Face


def _faces(**faces: Any) -> dict[str, Any]:
    data = copy.deepcopy(grass_block())
    data["compose"]["faces"] = faces
    return data


LAYERS = [{"shape": {"type": "grid", "rows": ["g"]}}]


def test_faces_parse_and_round_trip() -> None:
    spec = TextureSpec.model_validate(grass_block())
    assert spec.compose is not None
    assert set(spec.compose.faces) == {Face.TOP, Face.SIDE, Face.BOTTOM}
    assert spec.compose.is_drawn
    assert TextureSpec.model_validate_json(spec.model_dump_json()) == spec


def test_all_or_top_and_side_are_needed() -> None:
    with pytest.raises(ValidationError, match=r"missing 'side'"):
        TextureSpec.model_validate(_faces(top=LAYERS))
    TextureSpec.model_validate(_faces(all=LAYERS, top=LAYERS))
    TextureSpec.model_validate(_faces(top=LAYERS, side=LAYERS))


def test_layers_or_faces_but_not_both() -> None:
    both = grass_block()
    both["compose"] = both["compose"] | {"layers": LAYERS}
    with pytest.raises(ValidationError, match="exactly one of 'layers'"):
        TextureSpec.model_validate(both)
    with pytest.raises(ValidationError, match="exactly one of 'layers'"):
        TextureSpec.model_validate(_faces())


def test_a_face_needs_layers() -> None:
    with pytest.raises(ValidationError, match="at least 1"):
        TextureSpec.model_validate(_faces(all=[]))


def test_only_blocks_have_faces() -> None:
    data = copy.deepcopy(GRID_GEM)
    data["compose"] = data["compose"] | {"layers": [], "faces": {"all": LAYERS}}
    data["compose"]["legend"] = {"g": "#102030"}
    with pytest.raises(ValidationError, match=r"compose\.faces is only for kind='block'"):
        TextureSpec.model_validate(data)


def test_errors_name_the_face() -> None:
    bad = [{"shape": {"type": "grid", "rows": ["z"]}}]
    with pytest.raises(ValidationError, match=r"faces\.top\[0\] uses 'z'"):
        TextureSpec.model_validate(_faces(top=bad, side=LAYERS))
    with pytest.raises(ValidationError, match=r"faces\.side\[0\] uses material 'gold'"):
        TextureSpec.model_validate(_faces(top=LAYERS, side=[{"material": "gold"}]))
