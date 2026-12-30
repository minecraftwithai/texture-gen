"""SPEC-030: Blockbench projects read into models."""

import math
from typing import Any

import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st

from helpers.blockbench import box, data_url, free_box, group, painted, project
from texture_gen.core.model import (
    crop_parts,
    euler_matrix,
    face_rects,
    matrix_euler,
    parse_bbmodel,
    to_bbmodel,
)
from texture_gen.core.preview.model3d import model_samples, render_model
from texture_gen.domain.model import CubeFace, ModelSpec
from texture_gen.domain.types import RGBAImage
from texture_gen.errors import SpecError


def _turn(axis: int, degrees: float) -> Any:
    """A turn around one axis, written on its own (right-handed)."""
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    a, b = [(1, 2), (2, 0), (0, 1)][axis]
    out = np.eye(3)
    out[a, a], out[a, b], out[b, a], out[b, b] = c, -s, s, c
    return out


def _around(point: Any, origin: list[float], angles: list[float]) -> Any:
    """Blockbench: turn around x, then y, then z, all around the origin."""
    moved = np.array(point, dtype=float) - origin
    for axis in range(3):
        moved = _turn(axis, angles[axis]) @ moved
    return moved + origin


def _views(model: ModelSpec, atlas: RGBAImage) -> list[RGBAImage]:
    return [render_model(atlas, model, yaw, 20.0, 6) for yaw in (0, 60, 130, 200, 290)]


angles = st.tuples(*[st.floats(-180, 180).map(lambda a: round(a, 2))] * 3)


@given(degrees=angles)
def test_angles_come_back_from_their_turn(degrees: tuple[float, float, float]) -> None:
    turn = euler_matrix(degrees)
    np.testing.assert_allclose(euler_matrix(matrix_euler(turn)), turn, atol=1e-5)


@pytest.mark.parametrize("middle", [90.0, -90.0])
def test_angles_that_hide_an_axis(middle: float) -> None:
    turn = euler_matrix((25.0, middle, -40.0))
    np.testing.assert_allclose(euler_matrix(matrix_euler(turn)), turn, atol=1e-5)


# --- CA2 -------------------------------------------------------------------------------------
def test_groups_inside_groups_stand_as_in_blockbench() -> None:
    arm, hand, blade = (
        ([4, 20, 0], [30, 0, 15]),
        ([5, 10, 1], [0, 45, 0]),
        ([6, 4, 2], [10, 20, 30]),
    )
    low, high = [5, 2, 0], [7, 8, 3]
    elements = [
        box("held", low, high, [0, 0]),
        box("blade", low, high, [0, 0], origin=blade[0], rotation=blade[1]),
    ]
    inner = group("h", "Hand", ["held", "blade"], origin=hand[0], rotation=hand[1])
    outer = group("a", "Right Arm", [inner], origin=arm[0], rotation=arm[1])
    model = parse_bbmodel(project(elements, [outer])).model
    assert [part.name for part in model.parts] == ["hand", "hand_blade"]

    corners = [[x, y, z] for x in (5, 7) for y in (2, 8) for z in (0, 3)]
    still = [_around(_around(p, *hand), *arm) for p in corners]
    turned = [_around(_around(_around(p, *blade), *hand), *arm) for p in corners]
    for part, expected in zip(model.parts, (still, turned), strict=True):
        cube = part.cubes[0]
        start = np.array(cube.origin)
        points = [
            start + np.array([x, y, z]) * cube.size for x in (0, 1) for y in (0, 1) for z in (0, 1)
        ]
        found = [_around(p, list(part.pivot), list(part.rotation)) for p in points]
        np.testing.assert_allclose(found, expected, atol=1e-3)


# --- CA3 -------------------------------------------------------------------------------------
def _colors_at(model: ModelSpec, atlas: RGBAImage, points: list[list[float]]) -> list[int]:
    """Red (the column of 8 pixels) of the sample closest to each point."""
    samples, colors = model_samples(atlas, model, 8)
    unlit = [int(np.argmin(((samples - p) ** 2).sum(axis=1))) for p in points]
    return [int(colors[i, 0]) for i in unlit]


def _front(uv: list[float], **extra: Any) -> tuple[ModelSpec, RGBAImage]:
    faces = {"north": {"uv": uv, **extra}}
    data = project([free_box("b", [0, 0, 0], [8, 8, 8], faces)], ["b"])
    found = parse_bbmodel(data)
    assert found.atlas is not None
    return found.model, found.atlas


def test_a_face_shows_its_own_piece() -> None:
    model, atlas = _front([8, 0, 24, 8])  # columns 1 (red 30) and 2 (red 60)
    assert set(model.parts[0].cubes[0].faces or {}) == {CubeFace.FRONT}
    assert face_rects(model.parts[0].cubes[0]) == {CubeFace.FRONT: (8, 0, 16, 8)}
    # seen from the front, the left of the viewer is +x
    left, right = [7.5, 4, 0], [0.5, 4, 0]
    assert _colors_at(model, atlas, [left, right]) == [24, 48]
    turned, atlas = _front([24, 0, 8, 8])
    assert _colors_at(turned, atlas, [left, right]) == [48, 24]


def test_a_rotated_face_turns_clockwise() -> None:
    model, atlas = _front([8, 0, 24, 8], rotation=90)
    top, bottom = [4, 7.5, 0], [4, 0.5, 0]
    assert _colors_at(model, atlas, [top, bottom]) == [24, 48]  # the left column is now on top
    model, atlas = _front([8, 0, 24, 8], rotation=270)
    assert _colors_at(model, atlas, [top, bottom]) == [48, 24]


def _samples(model: ModelSpec, atlas: RGBAImage) -> Any:
    points, colors = model_samples(atlas, model, 3)
    rows = np.concatenate([np.round(points, 4), colors], axis=1)
    return rows[np.lexsort(rows.T[::-1])]


@pytest.mark.parametrize("mirror", [False, True])
def test_the_box_layout_face_by_face_looks_the_same(mirror: bool) -> None:
    """The same box as a layout and, with something Minecraft has not, one piece per face."""
    box_uv = box("b", [0, 0, 0], [6, 5, 4], [8, 4], mirror_uv=mirror)
    whole = parse_bbmodel(project([box_uv], ["b"]))
    free = parse_bbmodel(project([{**box_uv, "stretch": [1, 1, 1.0000001]}], ["b"]))
    assert whole.model.parts[0].cubes[0].uv == (8, 4)
    assert len(free.model.parts[0].cubes[0].faces or {}) == 6
    assert whole.atlas is not None
    np.testing.assert_allclose(
        _samples(whole.model, whole.atlas), _samples(free.model, whole.atlas), atol=1e-3
    )


def test_a_texture_larger_than_the_project_keeps_its_pixels() -> None:
    texture = {"name": "hd.png", "source": data_url(painted(128, 64))}
    data = project([box("b", [0, 0, 0], [8, 8, 8], [0, 0])], ["b"], textures=[texture])
    model = parse_bbmodel(data).model
    assert model.atlas == (64, 128)
    assert face_rects(model.parts[0].cubes[0])[CubeFace.FRONT] == (16, 16, 16, 16)


# --- names, textures and what is left out ----------------------------------------------------
def test_names_become_unique_snake_case() -> None:
    elements = [box(f"b{i}", [0, 0, 0], [2, 2, 2], [0, 0]) for i in range(5)]
    names = ["RightArm", "right arm", "Cabeça", "2nd leg", "%%"]
    tree = [group(f"g{i}", name, [f"b{i}"]) for i, name in enumerate(names)]
    parts = parse_bbmodel(project(elements, tree)).model.parts
    assert [p.name for p in parts] == ["right_arm", "right_arm_2", "cabeca", "part_2nd_leg", "part"]


def test_the_most_used_texture_is_painted() -> None:
    other = {"name": "other.png", "source": data_url(painted(16, 16))}
    faces = {name: {"uv": [0, 0, 8, 8], "texture": 1} for name in ("north", "south", "up")}
    elements = [
        free_box("a", [0, 0, 0], [8, 8, 8], faces),
        free_box("b", [0, 0, 0], [8, 8, 8], {"north": {"uv": [0, 0, 4, 4], "texture": 0}}),
    ]
    data = project(elements, ["a", "b"])
    data["textures"].append(other)
    found = parse_bbmodel(data)
    assert found.texture_index == 1
    assert [part.name for part in found.model.parts] == ["a"]
    assert "thing.png" in found.notes[0]
    assert parse_bbmodel(data, "thing").texture_index == 0
    with pytest.raises(SpecError, match=r"no texture 'x': it has thing.png, other.png"):
        parse_bbmodel(data, "x")


def test_what_cannot_be_painted_is_said() -> None:
    elements = [
        box("b", [0, 0, 0], [2, 2, 2], [0, 0]),
        box("c", [0, 0, 0], [2, 2, 2], [0, 0], visibility=False),
        {"uuid": "m", "type": "mesh", "name": "m"},
    ]
    found = parse_bbmodel(project(elements, ["b", "c", "m"]))
    assert found.notes == ("not painted, but kept in the file: 1 hidden box, 1 mesh",)
    assert found.animations == ("walk",)


def test_a_model_without_texture_can_be_painted_from_zero() -> None:
    data = project([box("b", [0, 0, 0], [2, 2, 2], [0, 0])], ["b"], textures=[])
    found = parse_bbmodel(data)
    assert found.atlas is None
    assert found.model.atlas == (32, 64)


def test_the_format_of_blockbench_5_keeps_groups_apart() -> None:
    elements = [box("b", [0, 0, 0], [2, 2, 2], [0, 0])]
    groups = [{"uuid": "g", "name": "leg", "origin": [1, 2, 3], "rotation": [0, 0, 30]}]
    tree = [{"uuid": "g", "isOpen": True, "children": ["b"]}]
    (part,) = parse_bbmodel(project(elements, tree, groups=groups)).model.parts
    assert (part.name, part.pivot, part.rotation) == ("leg", (1, 2, 3), (0, 0, 30))


def test_an_old_project_wrote_the_mirror_as_shade() -> None:
    element = box("b", [0, 0, 0], [2, 2, 2], [0, 0], shade=False)
    old = {"format_version": "4.0", "model_format": "modded_entity", "box_uv": True}
    (part,) = parse_bbmodel(project([element], ["b"], meta=old)).model.parts
    assert part.cubes[0].mirror


@pytest.mark.parametrize(
    ("data", "message"),
    [
        ([], "not a Blockbench project"),
        ({"elements": []}, "not a Blockbench project"),
        (project([], []), "no visible boxes"),
        (project([], [], meta={"format_version": "2.6"}), "old format 2.6"),
        (project([box("b", [0, 0], [2, 2, 2], [0, 0])], ["b"]), "invalid 'from'"),
    ],
)
def test_files_that_cannot_be_read(data: Any, message: str) -> None:
    with pytest.raises(SpecError, match=message):
        parse_bbmodel(data)


# --- CA5 -------------------------------------------------------------------------------------
def test_a_part_alone_looks_the_same_with_a_smaller_texture() -> None:
    faces = {"north": {"uv": [40, 8, 34, 14]}, "up": {"uv": [2, 20, 8, 24], "rotation": 90}}
    elements = [
        box("head", [-4, 20, -4], [4, 28, 4], [0, 0]),
        box("club", [6, 4, -8], [8, 6, 2], [32, 0]),
        free_box("spike", [6, 6, -6], [8, 9, -4], faces),
    ]
    tree = [
        group("h", "head", ["head"]),
        group("c", "club", ["club", "spike"], rotation=[20, 0, 5]),
    ]
    found = parse_bbmodel(project(elements, tree))
    assert found.atlas is not None
    small, texture = crop_parts(found.model, found.atlas, ["club"])
    assert texture is not None
    assert small.atlas[0] * small.atlas[1] < found.atlas.shape[0] * found.atlas.shape[1]
    alone = found.model.model_copy(update={"parts": (found.model.part("club"),)})
    for a, b in zip(_views(alone, found.atlas), _views(small, texture), strict=True):
        np.testing.assert_array_equal(a, b)
    with pytest.raises(SpecError, match="no part 'tail': it has head, club"):
        crop_parts(found.model, found.atlas, ["tail"])


def test_an_imported_model_written_again_reads_the_same() -> None:
    faces = {"north": {"uv": [40, 8, 34, 14], "rotation": 180}, "east": {"uv": [0, 0, 3.5, 2]}}
    elements = [
        box("a", [0, 0, 0], [4, 4, 4], [0, 0], mirror_uv=True),
        free_box("b", [0, 6, 0], [6, 12.5, 2], faces),
    ]
    first = parse_bbmodel(project(elements, [group("g", "body", ["a", "b"])]))
    assert first.atlas is not None
    from helpers.vanilla import png_bytes  # noqa: PLC0415

    again = parse_bbmodel(to_bbmodel(first.model, png_bytes(first.atlas), "x"))
    assert again.model == first.model
