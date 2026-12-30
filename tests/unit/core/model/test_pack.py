"""SPEC-021 CA1 and CA2: placing a new model's boxes and checking it."""

from typing import Any

import pytest

from helpers.custom_model import crab_model
from texture_gen.core.model import (
    ATLAS_SIZES,
    check_model,
    footprint,
    get_model,
    outside_atlas,
    overlapping_faces,
    pack_uvs,
    resolve_model,
)
from texture_gen.domain.model import CubeSpec, ModelSpec
from texture_gen.errors import SpecError


def _model(data: dict[str, Any]) -> ModelSpec:
    return ModelSpec.model_validate(data)


def _box(size: tuple[int, int, int], **extra: Any) -> dict[str, Any]:
    return {"origin": [0, 0, 0], "size": list(size), **extra}


def test_footprint() -> None:
    assert footprint(CubeSpec(origin=(0, 0, 0), size=(8, 12, 4))) == (24, 16)


def test_pack_places_every_box_without_overlaps() -> None:
    packed = pack_uvs(_model(crab_model()))
    assert all(cube.uv is not None for part in packed.parts for cube in part.cubes)
    assert outside_atlas(packed) == []
    assert overlapping_faces(packed) == []
    check_model(packed)


def test_pack_picks_the_smallest_atlas() -> None:
    small = pack_uvs(_model({"parts": [{"name": "a", "cubes": [_box((8, 8, 8))]}]}))
    assert (small.texture_width, small.texture_height) == ATLAS_SIZES[0]
    wide = pack_uvs(_model({"parts": [{"name": "a", "cubes": [_box((32, 8, 8))]}]}))
    assert (wide.texture_width, wide.texture_height) == (128, 64)
    crab = pack_uvs(_model(crab_model()))
    assert (crab.texture_width, crab.texture_height) == (64, 32)


def test_pack_keeps_explicit_uvs_and_goes_around_them() -> None:
    data = {
        "parts": [
            {"name": "a", "cubes": [_box((8, 8, 8), uv=[0, 0])]},
            {"name": "b", "cubes": [_box((8, 8, 8))]},
        ]
    }
    packed = pack_uvs(_model(data))
    assert packed.parts[0].cubes[0].uv == (0, 0)
    assert packed.parts[1].cubes[0].uv == (32, 0)
    assert overlapping_faces(packed) == []


def test_pack_is_deterministic_and_idempotent() -> None:
    first = pack_uvs(_model(crab_model()))
    assert first == pack_uvs(_model(crab_model()))
    assert pack_uvs(first) == first


def test_pack_respects_a_given_size() -> None:
    data = {
        "texture_width": 128,
        "texture_height": 128,
        "parts": [{"name": "a", "cubes": [_box((4, 4, 4))]}],
    }
    packed = pack_uvs(_model(data))
    assert (packed.texture_width, packed.texture_height) == (128, 128)


def test_too_big_to_fit() -> None:
    data = {"parts": [{"name": "a", "cubes": [_box((500, 500, 40))]}]}
    with pytest.raises(SpecError, match="do not fit in a 1024x1024 atlas"):
        pack_uvs(_model(data))


@pytest.mark.parametrize(
    ("data", "match"),
    [
        ({"parts": [{"name": "a", "cubes": [_box((8, 0, 0))]}]}, r"a\[0\] has size \[8, 0, 0\]"),
        (
            {"parts": [{"name": "a", "cubes": [_box((4, 4, 4))] * 257}]},
            "257 boxes, more than 256",
        ),
        (
            {
                "texture_width": 64,
                "texture_height": 32,
                "parts": [{"name": "a", "cubes": [_box((8, 8, 8), uv=[60, 0])]}],
            },
            r"outside the 64x32 atlas: a\[0\]",
        ),
        (
            {
                "parts": [
                    {"name": "a", "cubes": [_box((8, 8, 8), uv=[0, 0])]},
                    {"name": "b", "cubes": [_box((4, 8, 8), uv=[4, 0])]},
                ]
            },
            r"boxes a\[0\] and b\[0\] share atlas pixels",
        ),
    ],
)
def test_check_model_says_what_to_fix(data: dict[str, Any], match: str) -> None:
    with pytest.raises(SpecError, match=match):
        resolve_model(_model(data))


def test_overlays_may_share_pixels() -> None:
    data = {
        "parts": [
            {"name": "a", "cubes": [_box((8, 8, 8), uv=[0, 0])]},
            {"name": "b", "overlay": True, "cubes": [_box((8, 8, 8), uv=[0, 0])]},
        ]
    }
    resolve_model(_model(data))


def test_resolve_model_by_name() -> None:
    assert resolve_model("creeper") == get_model("creeper").model
