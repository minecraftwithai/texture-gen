"""SPEC-034: one drawing over every face of a part."""

import time
from typing import Any

import numpy as np
import pytest
from pydantic import ValidationError

from texture_gen.core.compose import layer_strokes
from texture_gen.core.compose.coat import coat_cells, plate_centers
from texture_gen.core.model import resolve_model
from texture_gen.core.model.surface import Surface, surface
from texture_gen.domain.compose import Coat, ComposeSpec, LayerSpec
from texture_gen.domain.model import CubeSpec, FaceUV, ModelSpec, PartFace

PATTERNS = ("gradient", "scales", "plates", "spots")
BOX = {"name": "body", "cubes": [{"origin": [-6, 0, -9], "size": [12, 10, 18]}]}
TAIL = {
    "name": "tail",
    "cubes": [{"origin": [-3, 2, 9], "size": [6, 6, 6]}],
    "pivot": [0, 5, 9],
    "repeat": {"count": 5, "step": [0, 0, 6], "end_scale": 0.5},
}


def _layer(part: str = "body", **shape: Any) -> LayerSpec:
    outer = {key: shape.pop(key) for key in ("face", "mirror", "cube", "erase") if key in shape}
    return LayerSpec.model_validate({"part": part, "shape": {"type": "coat", **shape}, **outer})


def _painted(layer: LayerSpec, *parts: dict[str, Any], seed: int = 0) -> tuple[Surface, np.ndarray]:
    """Every texel of the layer's parts and its character."""
    model = resolve_model(ModelSpec.model_validate({"parts": list(parts or (BOX,))}))
    own = model.group(layer.part or "")
    assert isinstance(layer.shape, Coat)
    cells = coat_cells(layer.shape, layer, own, model.atlas, seed)
    skin = surface([c for part in own for c in part.cubes], PartFace.ALL, *model.atlas)
    assert skin is not None
    return skin, cells[skin.rows, skin.cols]


def test_texels_are_where_the_face_says() -> None:
    cube = CubeSpec(origin=(0, 0, 0), size=(4, 2, 6), uv=(0, 0))
    skin = surface([cube], PartFace.FRONT, 32, 32)
    assert skin is not None
    assert len(skin) == 8
    assert (skin.rows[0], skin.cols[0]) == (6, 6)
    assert skin.points[0].tolist() == [3.5, 1.5, 0]
    turned = surface([cube.model_copy(update={"mirror": True})], PartFace.LEFT, 32, 32)
    assert turned is not None
    assert set(turned.points[:, 0]) == {0.0}
    assert set(turned.cols) == set(range(6))


def test_a_straight_gradient_has_one_tone_per_height() -> None:
    skin, chars = _painted(_layer(pattern="gradient", tones="abcde", edge="straight"))
    for height in np.unique(skin.points[:, 1]):
        assert len(set(chars[skin.points[:, 1] == height])) == 1
    assert set(chars[skin.points[:, 1] == 10]) == {"a"}
    assert set(chars[skin.points[:, 1] == 0]) == {"e"}
    counts = [int((chars[skin.axis == 2] == tone).sum()) for tone in "abcde"]
    assert len(set(counts)) == 1


@pytest.mark.parametrize(
    ("toward", "axis", "sign"),
    [("up", 1, 1), ("front", 2, -1), ("back", 2, 1), ("left", 0, -1), ("right", 0, 1)],
)
def test_gradient_directions(toward: str, axis: int, sign: int) -> None:
    skin, chars = _painted(_layer(pattern="gradient", tones="ab", toward=toward, edge="straight"))
    along = skin.points[:, axis] * sign
    assert along[chars == "a"].max() < along[chars == "b"].min()


@pytest.mark.parametrize("pattern", ["plates", "spots"])
def test_drawings_go_on_around_the_corners(pattern: str) -> None:
    skin, chars = _painted(_layer(pattern="spots", tones="a", size=6))
    if pattern == "plates":
        centers = plate_centers(skin.points, 6.0, np.random.default_rng(1))[1]
        chars = np.array([str(center) for center in centers])
    side, top = skin.axis == 0, (skin.axis == 1) & (skin.points[:, 1] == 10)
    same = near = 0
    for index in np.flatnonzero(side & (skin.points[:, 1] == 9.5)):
        gap = np.linalg.norm(skin.points[top] - skin.points[index], axis=1)
        near += 1
        same += chars[top][gap.argmin()] == chars[index]
    assert near == 36
    assert same / near > 0.6


def test_a_group_gradient_never_goes_back() -> None:
    layer = _layer(
        "tail", pattern="gradient", tones="abcdefgh", toward="back", span="group", edge="straight"
    )
    skin, chars = _painted(layer, TAIL)
    order = np.argsort(skin.points[:, 2], kind="stable")
    levels = np.array([ord(char) for char in chars[order]])
    assert (np.diff(levels) >= 0).all()
    assert (chars[order][0], set(chars)) == ("a", set("abcdefgh"))


def test_part_shares_are_of_each_copy() -> None:
    layer = _layer("tail", pattern="gradient", tones="w", area={"y": [0, 0.5]}, edge="straight")
    model = resolve_model(ModelSpec.model_validate({"parts": [TAIL]}))
    assert isinstance(layer.shape, Coat)
    cells = coat_cells(layer.shape, layer, model.group("tail"), model.atlas, 0)
    for part in model.parts:
        skin = surface(part.cubes, PartFace.SIDES, *model.atlas)
        assert skin is not None
        assert (cells[skin.rows, skin.cols] == "w").mean() == pytest.approx(0.5, abs=0.2)


def test_a_jagged_area_stays_close_to_its_edge() -> None:
    skin, chars = _painted(_layer(pattern="gradient", tones="w", size=4, area={"y": [0, 0.5]}))
    height = skin.points[:, 1]
    assert (chars[height < 2.5] == "w").all()
    assert (chars[height > 7.5] == ".").all()
    assert set(chars[(height > 3) & (height < 7)]) == {"w", "."}


@pytest.mark.parametrize("pattern", ["scales", "plates", "spots"])
def test_the_area_limits_every_pattern(pattern: str) -> None:
    skin, chars = _painted(_layer(pattern=pattern, tones="abc", size=3, area={"z": [0.5, 1]}))
    assert (chars != ".").any()
    assert (chars[skin.points[:, 2] < -3.5] == ".").all()


@pytest.mark.parametrize("pattern", PATTERNS)
@pytest.mark.parametrize("toward", ["down", "back"])
def test_mirror_gives_equal_sides(pattern: str, toward: str) -> None:
    skin, chars = _painted(
        _layer(pattern=pattern, tones="abc", toward=toward, mirror="x", area={"x": [0.5, 1]})
    )
    where = {tuple(point): char for point, char in zip(skin.points, chars, strict=True)}
    assert (chars != ".").any()
    assert all(where[(-x, y, z)] == char for (x, y, z), char in where.items())


@pytest.mark.parametrize("pattern", ["gradient", "plates", "spots"])
def test_only_the_seed_changes_the_drawing(pattern: str) -> None:
    layer = _layer(pattern=pattern, tones="abc")
    first, again, other = (_painted(layer, seed=seed)[1] for seed in (1, 1, 2))
    assert (first == again).all()
    assert (first != other).any()


def test_face_limits_and_dots_paint_nothing() -> None:
    skin, chars = _painted(_layer(pattern="scales", tones="k..", face="top"))
    top = (skin.axis == 1) & (skin.points[:, 1] == 10)
    assert set(chars[~top]) == {"."}
    assert set(chars[top]) == {"k", "."}


def test_spots_keep_their_distance() -> None:
    skin, chars = _painted(_layer(pattern="spots", tones="a", size=1, spacing=5))
    points = skin.points[chars == "a"]
    gaps = np.linalg.norm(points[:, None] - points[None], axis=-1)
    assert len(points) > 10
    assert gaps[gaps > 0].min() >= 5 - 1e-3


def test_imported_faces_are_painted_by_position() -> None:
    faces = {
        "front": FaceUV(uv=(0, 0, 4, 8)),
        "back": FaceUV(uv=(8, 8, 4, 0)),
        "right": FaceUV(uv=(8, 0, 16, 4), rotation=90),
    }
    cube = CubeSpec(origin=(0, 0, 0), size=(4, 8, 4), faces=faces)  # type: ignore[arg-type]
    skin = surface([cube], PartFace.ALL, 16, 16)
    assert skin is not None
    at = {
        (int(r), int(c)): tuple(p)
        for r, c, p in zip(skin.rows, skin.cols, skin.points, strict=True)
    }
    assert at[0, 0] == (3.5, 7.5, 0)
    assert at[0, 4] == (3.5, 0.5, 4)
    assert sorted({p[1] for p in at.values()}) == [i + 0.5 for i in range(8)]
    # Turned clockwise: the left column of the piece is the top row of the face.
    assert {at[row, 8][1] for row in range(4)} == {7.5}


def test_a_shared_texture_is_painted_once() -> None:
    fin = {
        "name": "fin",
        "cubes": [{"origin": [6, 0, 0], "size": [1, 6, 6]}],
        "repeat": {"count": 4, "step": [0, 0, 1], "linked": False, "same_texture": True},
    }
    one = {**fin, "repeat": {**fin["repeat"], "count": 2}}  # type: ignore[dict-item]
    layer = _layer("fin", pattern="plates", tones="abc")
    four, two = _painted(layer, fin)[1], _painted(layer, one)[1]
    size = len(four) // 4
    assert (four[:size] == two[:size]).all()


@pytest.mark.parametrize(
    ("data", "message"),
    [
        ({"shape": {"type": "coat", "pattern": "spots", "tones": "a"}}, "set 'part'"),
        (
            {
                "part": "b",
                "mirror": "y",
                "shape": {"type": "coat", "pattern": "spots", "tones": "a"},
            },
            "mirror 'x'",
        ),
        (
            {
                "part": "b",
                "material": "m",
                "shape": {"type": "coat", "pattern": "spots", "tones": "a"},
            },
            "'legend'.*remove",
        ),
        (
            {
                "part": "b",
                "shape": {"type": "coat", "pattern": "spots", "tones": "a", "area": {"y": [1, 0]}},
            },
            "area.y",
        ),
    ],
)
def test_errors_say_what_to_change(data: dict[str, Any], message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        LayerSpec.model_validate(data)


def test_unknown_characters_are_named() -> None:
    layer = {"part": "b", "shape": {"type": "coat", "pattern": "spots", "tones": "az"}}
    with pytest.raises(ValidationError, match=r"'z' at 'tones', character 1"):
        ComposeSpec.model_validate(
            {"model": "creeper", "legend": {"a": "#ffffff"}, "layers": [layer]}
        )


@pytest.mark.perf
def test_a_large_mob_is_quick() -> None:
    cubes = [{"origin": [i % 20 * 8, i // 20 * 8, 0], "size": [8, 8, 8]} for i in range(200)]
    model = resolve_model(ModelSpec.model_validate({"parts": [{"name": "body", "cubes": cubes}]}))
    layers = [_layer(pattern=pattern, tones="abc") for pattern in PATTERNS]
    spec = ComposeSpec.model_validate(
        {
            "model": model,
            "legend": {"a": "#ffffff", "b": "#aaaaaa", "c": "#555555"},
            "layers": layers,
        }
    )
    start = time.perf_counter()
    for layer in layers:
        layer_strokes(spec, layer, model.atlas, model=model)
    assert time.perf_counter() - start < 2
