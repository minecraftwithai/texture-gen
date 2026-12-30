"""SPEC-033: linked, repeated and mirrored parts."""

import itertools
from typing import Any

import numpy as np
import pytest
from pydantic import ValidationError

from texture_gen.core.model import (
    euler_matrix,
    expand_parts,
    parse_bbmodel,
    part_corners,
    posed,
    resolve_model,
    to_bbmodel,
)
from texture_gen.domain.model import ModelSpec
from texture_gen.errors import SpecError

BODY = {"name": "body", "pivot": [0, 10, 0], "cubes": [{"origin": [-4, 6, -8], "size": [8, 8, 16]}]}


def _part(name: str, **extra: Any) -> dict[str, Any]:
    return {"name": name, "cubes": [{"origin": [-1, -1, 0], "size": [2, 2, 6]}], **extra}


def _model(*parts: dict[str, Any]) -> ModelSpec:
    return ModelSpec.model_validate({"parts": list(parts)})


def _names(model: ModelSpec) -> list[str]:
    return [part.name for part in model.parts]


def _corners(model: ModelSpec) -> dict[str, np.ndarray]:
    return {part.name: part_corners(part) for part in posed(model).parts}


def _same_points(a: np.ndarray, b: np.ndarray) -> bool:
    gaps = np.linalg.norm(a[:, None] - b[None], axis=-1)
    return bool(gaps.min(axis=1).max() < 1e-3 and gaps.min(axis=0).max() < 1e-3)


def test_a_part_follows_three_levels() -> None:
    turns = [(20.0, 30.0, 10.0), (0.0, -40.0, 15.0), (35.0, 5.0, 0.0)]
    model = expand_parts(
        _model(
            {**BODY, "rotation": turns[0]},
            _part("arm", parent="body", at=[4, 2, 0], rotation=turns[1]),
            _part("hand", parent="arm", at=[0, 0, 6], rotation=turns[2]),
        )
    )
    m0, m1, m2 = (euler_matrix(turn) for turn in turns)
    arm = np.array([0, 10, 0]) + m0 @ np.array([4, 2, 0])
    hand = arm + m0 @ m1 @ np.array([0, 0, 6])
    local = np.array(list(itertools.product((-1, 1), (-1, 1), (0, 6))))
    assert _same_points(_corners(model)["hand"], hand + local @ (m0 @ m1 @ m2).T)


def test_pivot_is_written_with_the_model_straight() -> None:
    by_at = _model({**BODY, "rotation": [30, 0, 0]}, _part("tail", parent="body", at=[0, 0, 8]))
    tail = {
        "name": "tail",
        "parent": "body",
        "pivot": [0, 10, 8],
        "cubes": [{"origin": [-1, 9, 8], "size": [2, 2, 6]}],
    }
    by_pivot = _model({**BODY, "rotation": [30, 0, 0]}, tail)
    a, b = _corners(expand_parts(by_at)), _corners(expand_parts(by_pivot))
    assert _same_points(a["tail"], b["tail"])


@pytest.mark.parametrize("end_scale", [1.0, 0.3, 2.0])
def test_a_straight_chain_has_no_gaps(end_scale: float) -> None:
    model = expand_parts(
        _model(
            BODY,
            _part(
                "tail",
                parent="body",
                at=[0, 0, 8],
                repeat={"count": 7, "step": [0, 0, 6], "end_scale": end_scale},
            ),
        )
    )
    assert _names(model)[1:] == [f"tail_{i}" for i in range(1, 8)]
    assert [part.parent for part in model.parts][1:] == ["body", *_names(model)[1:-1]]
    boxes = [part.cubes[0] for part in model.parts[1:]]
    for a, b in itertools.pairwise(boxes):
        assert a.origin[2] + a.size[2] == pytest.approx(b.origin[2])
        assert a.origin[0] + a.size[0] / 2 == pytest.approx(0)
        assert all(float(side).is_integer() for side in b.size)
    assert boxes[-1].size[2] == max(1, round(6 * end_scale))


def test_the_end_of_a_chain_and_one_copy() -> None:
    model = expand_parts(
        _model(
            BODY,
            _part("tail", parent="body", at=[0, 0, 8], repeat={"count": 3, "step": [0, 0, 6]}),
            _part("fluke", parent="tail", at=[0, 0, 0]),
            _part("spike", parent="tail_2", at=[0, 1, 0]),
        )
    )
    parts = {part.name: part for part in model.parts}
    assert (parts["fluke"].parent, parts["fluke"].pivot) == ("tail_3", (0, 10, 26))
    assert (parts["spike"].parent, parts["spike"].pivot) == ("tail_2", (0, 11, 14))


def test_side_by_side_and_ring() -> None:
    row = {"count": 4, "step": [0, 0, 3], "linked": False}
    ring = {"count": 8, "rotation": [0, 45, 0], "linked": False}
    model = expand_parts(
        _model(
            BODY,
            _part("spine", parent="body", at=[0, 4, -6], repeat=row),
            _part("arm", parent="body", at=[0, -4, 0], repeat=ring),
            _part("claw", parent="arm", at=[0, 0, 6], repeat={"count": 2, "step": [0, 0, 6]}),
        )
    )
    parts = {part.name: part for part in model.parts}
    assert [parts[f"spine_{i}"].pivot[2] for i in range(1, 5)] == [-6, -3, 0, 3]
    assert {parts[f"spine_{i}"].parent for i in range(1, 5)} == {"body"}
    assert parts["claw_8_1"].parent == "arm_8"
    assert parts["claw_8_2"].parent == "claw_8_1"
    centers = {name: points.mean(axis=0) for name, points in _corners(model).items()}
    for i in range(1, 9):
        reach = centers[f"claw_{i}_2"] - np.array([0, 6, 0])
        assert np.linalg.norm(reach) == pytest.approx(15)
        angle = np.degrees(np.arctan2(reach[0], reach[2])) % 360
        assert angle == pytest.approx(45 * (i - 1), abs=1e-3)


def test_mirror_is_exact() -> None:
    model = resolve_model(
        _model(
            {**BODY, "rotation": [15, 0, 0]},
            _part(
                "right_arm",
                parent="body",
                at=[4, 0, 0],
                rotation=[10, 70, 20],
                mirror_as="left_arm",
                repeat={"count": 3, "step": [0, 0, 6], "rotation": [5, 10, 0], "end_scale": 0.5},
            ),
            _part("right_hand", parent="right_arm", at=[1, 0, 0], mirror_as="left_hand"),
        )
    )
    corners = _corners(model)
    parts = {part.name: part for part in model.parts}
    assert parts["left_hand"].parent == "left_arm_3"
    for name in ("arm_1", "arm_2", "arm_3", "hand"):
        assert _same_points(corners[f"right_{name}"] * [-1, 1, 1], corners[f"left_{name}"])
        right, left = parts[f"right_{name}"].cubes[0], parts[f"left_{name}"].cubes[0]
        assert (left.uv, left.mirror) == (right.uv, not right.mirror)


def test_same_texture_takes_one_place() -> None:
    row = {"count": 5, "step": [0, 0, 3], "linked": False, "same_texture": True}
    model = resolve_model(
        _model(BODY, _part("spine", repeat=row), _part("fin", texture_from="spine_2"))
    )
    assert len({part.cubes[0].uv for part in model.parts}) == 2


def test_expanding_twice_changes_nothing() -> None:
    once = resolve_model(
        _model(
            BODY,
            _part("leg", parent="body", at=[3, -4, 0], mirror_as="left_leg", repeat={"count": 2}),
        )
    )
    assert resolve_model(once) == once
    assert resolve_model(ModelSpec.model_validate_json(once.model_dump_json())) == once


def test_bbmodel_nests_the_groups() -> None:
    chain = {"count": 3, "step": [0, 0, 6], "rotation": [12, 8, 0]}
    model = resolve_model(
        _model(
            {**BODY, "rotation": [10, 0, 0]},
            _part("tail", parent="body", at=[0, 0, 8], repeat=chain),
        )
    )
    project = to_bbmodel(model, b"", "eel")
    (body,) = project["outliner"]
    names = []
    group = body
    while group is not None:
        names.append(group["name"])
        group = next((c for c in group["children"] if isinstance(c, dict)), None)
    assert names == ["body", "tail_1", "tail_2", "tail_3"]
    project["textures"] = []
    back = _corners(parse_bbmodel(project).model)
    for name, points in _corners(model).items():
        assert _same_points(points, back[name])


@pytest.mark.parametrize(
    ("parts", "message"),
    [
        ([_part("a", parent="b")], r"'a'.*no part 'b'.*a"),
        ([_part("a", parent="b"), _part("b", parent="a")], "circle.*a.*b"),
        ([_part("a", repeat={"count": 2}), _part("a_1")], "'a_1'"),
        ([BODY, _part("a", mirror_as="body")], "'body'"),
        (
            [
                _part("a", repeat={"count": 2, "linked": False}),
                _part("b", parent="a", pivot=[1, 0, 0]),
            ],
            "'b'.*'at'",
        ),
        ([BODY, _part("a", texture_from="body")], "'a'.*same sizes"),
        ([_part("a", texture_from="c")], "'a'.*no part 'c'"),
        ([_part("a", texture_from="b"), _part("b", texture_from="a")], "circle"),
        (
            [{"name": "a", "cubes": [{"origin": [0, 0, 0], "size": [1, 1, 1], "faces": {}}],
              "mirror_as": "b"}],
            "'a'.*faces",
        ),
    ],
)  # fmt: skip
def test_errors_say_what_to_change(parts: list[dict[str, Any]], message: str) -> None:
    with pytest.raises(SpecError, match=message):
        resolve_model(_model(*parts))


def test_field_errors() -> None:
    with pytest.raises(ValidationError, match=r"'at'.*'parent'"):
        _model(_part("a", at=[0, 0, 0]))
    with pytest.raises(ValidationError, match="'at' or 'pivot'"):
        _model(BODY, _part("a", parent="body", at=[0, 0, 0], pivot=[0, 1, 0]))
    with pytest.raises(ValidationError, match="same_texture"):
        _model(_part("a", repeat={"count": 2, "end_scale": 0.5, "same_texture": True}))


def test_the_copies_have_their_own_limit() -> None:
    many = _part("a", repeat={"count": 32, "step": [0, 0, 6], "same_texture": True})
    parts = [{**many, "name": f"p{chr(97 + i)}"} for i in range(9)]
    assert len(resolve_model(_model(*parts)).parts) == 288
    parts = [{**many, "name": f"p{chr(97 + i // 26)}{chr(97 + i % 26)}"} for i in range(33)]
    with pytest.raises(SpecError, match="1056 boxes, more than 1024"):
        resolve_model(_model(*parts))
