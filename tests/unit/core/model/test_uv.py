"""SPEC-020 CA1 and CA2: box UV layout and the vanilla models."""

import numpy as np
import pytest

from texture_gen.core.model import (
    face_rects,
    get_model,
    list_models,
    outside_atlas,
    overlapping_faces,
    sides_rect,
    target_rects,
    unpainted_faces,
    uv_mask,
)
from texture_gen.domain.model import CubeFace, CubeSpec, ModelSpec, PartFace, PartSpec
from texture_gen.errors import SpecError

CUBE = CubeSpec(origin=(0, 0, 0), size=(8, 12, 4), uv=(16, 16))


def test_face_rects_follow_the_box_layout() -> None:
    assert face_rects(CUBE) == {
        CubeFace.TOP: (20, 16, 8, 4),
        CubeFace.BOTTOM: (28, 16, 8, 4),
        CubeFace.RIGHT: (16, 20, 4, 12),
        CubeFace.FRONT: (20, 20, 8, 12),
        CubeFace.LEFT: (28, 20, 4, 12),
        CubeFace.BACK: (32, 20, 8, 12),
    }
    assert sides_rect(CUBE) == (16, 20, 24, 12)


def test_mirror_swaps_right_and_left() -> None:
    plain, mirrored = face_rects(CUBE), face_rects(CUBE.model_copy(update={"mirror": True}))
    assert mirrored[CubeFace.RIGHT] == plain[CubeFace.LEFT]
    assert mirrored[CubeFace.LEFT] == plain[CubeFace.RIGHT]
    assert mirrored[CubeFace.FRONT] == plain[CubeFace.FRONT]


def test_target_rects() -> None:
    assert target_rects(CUBE, PartFace.SIDES) == [(16, 20, 24, 12)]
    assert len(target_rects(CUBE, PartFace.ALL)) == 6
    assert target_rects(CUBE, PartFace.TOP) == [(20, 16, 8, 4)]
    flat = CUBE.model_copy(update={"size": (8, 12, 0)})
    assert target_rects(flat, PartFace.TOP) == []


def test_uv_mask_covers_exactly_the_faces() -> None:
    model = ModelSpec(
        texture_width=64, texture_height=32, parts=(PartSpec(name="body", cubes=(CUBE,)),)
    )
    mask = uv_mask(model)
    assert int(mask.sum()) == 2 * (8 * 4) + 24 * 12
    assert mask[16, 20] and mask[31, 39]
    assert not mask[16, 16]
    assert not mask[16, 36]


@pytest.mark.parametrize("name", ["creeper", "iron_golem", "zombie"])
def test_vanilla_models_fit_without_overlaps(name: str) -> None:
    model = get_model(name).model
    assert outside_atlas(model) == []
    assert overlapping_faces(model) == []
    assert uv_mask(model).any()


def test_vanilla_model_sizes_and_textures() -> None:
    assert list_models() == [
        "armor_full",
        "armor_leggings",
        "armor_outer",
        "creeper",
        "iron_golem",
        "zombie",
    ]
    golem = get_model("iron_golem")
    assert golem.texture == "entity/iron_golem/iron_golem"
    assert (golem.model.texture_width, golem.model.texture_height) == (128, 128)
    creeper = get_model("creeper").model
    assert (creeper.texture_width, creeper.texture_height) == (64, 32)
    head = creeper.part("head").cubes[0]
    assert head.origin == (-4.0, 18.0, -4.0)
    assert head.size == (8, 8, 8)
    assert [p.name for p in get_model("zombie").model.parts if p.overlay] == ["hat"]


def test_unknown_model_lists_the_valid_ones() -> None:
    with pytest.raises(SpecError, match="creeper, iron_golem, zombie"):
        get_model("dragon")


def test_unpainted_faces_names_part_and_face() -> None:
    model = get_model("creeper").model
    painted = uv_mask(model)
    assert unpainted_faces(model, painted) == []
    painted = painted.copy()
    painted[8 + 2, 8 + 3] = False  # head front
    assert unpainted_faces(model, painted) == ["head.front"]
    assert unpainted_faces(model, np.zeros_like(painted))[0] == "head.top"
