"""SPEC-036: models that only turn the ways old versions of the game can show."""

from itertools import product
from typing import Any

import numpy as np
import pytest

from helpers.item_model import texels
from texture_gen.core.model import fit_angles, hold_model, item_model, resolve_model
from texture_gen.core.model.angles import ANGLES
from texture_gen.core.preview.model3d import model_samples
from texture_gen.domain.hand import HeldModel
from texture_gen.domain.model import CubeFace, ModelSpec
from texture_gen.domain.types import RGBAImage

FLAT = dict.fromkeys(CubeFace, 1.0)
BOX = {"origin": [1, 2, 3], "size": [3, 5, 4]}


def _model(*parts: dict[str, Any]) -> ModelSpec:
    written = [{"name": f"p{i}", "cubes": [BOX], **part} for i, part in enumerate(parts)]
    return resolve_model(ModelSpec.model_validate({"parts": written}), small=True)


def _numbered(model: ModelSpec) -> RGBAImage:
    img = np.full((*model.atlas, 4), 255, dtype=np.uint8)
    img[..., 1], img[..., 0] = np.mgrid[0 : model.atlas[0], 0 : model.atlas[1]]
    return img


def _seen(model: ModelSpec) -> Any:
    points, colors = model_samples(_numbered(model), model, 1, FLAT)
    rows = np.concatenate([np.round(points, 3) + 0.0, colors[:, :2]], axis=1)
    return rows[np.lexsort(rows.T[::-1])]


# --- CA2 -------------------------------------------------------------------------------------
@pytest.mark.parametrize("seed", range(12))
def test_every_box_has_one_axis_and_a_known_angle(seed: int) -> None:
    rng = np.random.default_rng(seed)
    turns = rng.uniform(-180, 180, (3, 3)).round(1).tolist()
    model = _model(
        {"rotation": turns[0], "pivot": [1, 1, 1]},
        {"rotation": turns[1], "parent": "p0"},
        {"rotation": turns[2], "parent": "p1", "pivot": [0, 5, 0]},
    )
    fitted, _ = fit_angles(model)
    data = item_model(fitted, hold_model(fitted, HeldModel()), "a:item/b", shelf=False)
    for element in data["elements"]:
        rotation = element.get("rotation", {"axis": "x", "angle": 0})
        assert rotation["axis"] in "xyz"
        assert rotation["angle"] in ANGLES
        assert set(rotation) <= {"axis", "angle", "origin"}
    assert "on_shelf" not in data["display"]


@pytest.mark.parametrize("turn", list(product((0, 90, 180, -90), repeat=3))[::5])
@pytest.mark.parametrize("mirror", [False, True])
def test_quarter_turns_change_nothing_that_is_seen(
    turn: tuple[float, float, float], mirror: bool
) -> None:
    box = {**BOX, "mirror": mirror}
    model = _model(
        {"rotation": turn, "pivot": [2, 0, 1], "cubes": [box]},
        {"parent": "p0", "rotation": [0, 0, 22.5], "pivot": [4, 7, 5]},
    )
    fitted, changed = fit_angles(model)
    assert not changed
    np.testing.assert_allclose(_seen(fitted), _seen(model), atol=2e-3)


def test_the_file_shows_a_box_that_was_stood_up_like_the_preview() -> None:
    model = _model({"rotation": [90, 0, 22.5], "pivot": [2, 1, 0]})
    fitted, _ = fit_angles(model)
    held = hold_model(fitted, HeldModel(grip=(2.0, 1.0, 3.0)))
    points, places = texels(item_model(fitted, held, "a:item/b"), fitted.atlas)
    seen = _seen(fitted)
    center = lambda rows: rows[:, :3] - rows[:, :3].mean(axis=0)  # noqa: E731
    order = np.lexsort(places.T)
    mine = np.lexsort(seen[:, 3:].T)
    spread = np.linalg.norm(center(points)[order], axis=1)
    np.testing.assert_allclose(
        spread / spread.max(),
        np.linalg.norm(center(seen)[mine], axis=1) / np.linalg.norm(center(seen), axis=1).max(),
        atol=1e-2,
    )


# --- CA3 -------------------------------------------------------------------------------------
def test_the_nearest_angle_and_how_far_it_is() -> None:
    fitted, changed = fit_angles(_model({}, {"rotation": [0, 30, 0]}, {"rotation": [100, 0, 0]}))
    assert [part.rotation for part in fitted.parts] == [(0, 0, 0), (0, 22.5, 0), (0, 0, 0)]
    assert [(one.part, one.asked, one.got, one.off) for one in changed] == [
        ("p1", (0, 30, 0), (0, 22.5, 0), 7.5),
        ("p2", (100, 0, 0), (90, 0, 0), 10.0),
    ]


def test_parts_stay_joined() -> None:
    held = {"parent": "p0", "pivot": [1, 7, 3], "cubes": [{"origin": [1, 7, 3], "size": [1, 4, 1]}]}
    fitted, _ = fit_angles(_model({"rotation": [0, 0, 30], "pivot": [1, 2, 3]}, held))
    # The end of the first box, which holds the second, after the 22.5 degrees it really got.
    angle = np.radians(22.5)
    end = (1 - 5 * np.sin(angle), 2 + 5 * np.cos(angle), 3)
    np.testing.assert_allclose(fitted.parts[1].pivot, end, atol=1e-4)
