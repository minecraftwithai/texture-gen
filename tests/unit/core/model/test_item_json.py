"""SPEC-031: a model as an item of the game."""

from typing import Any

import numpy as np
import pytest

from helpers.item_model import displayed, texels
from texture_gen.core.model import hold_model, item_model, resolve_model
from texture_gen.core.preview.model3d import model_samples
from texture_gen.domain.hand import HeldModel, ItemDisplay
from texture_gen.domain.model import CubeFace, ModelSpec
from texture_gen.domain.types import RGBAImage
from texture_gen.errors import SpecError

TIPS: dict[str, tuple[int, int, int]] = {
    "up": (0, 1, 0),
    "down": (0, -1, 0),
    "north": (0, 0, -1),
    "south": (0, 0, 1),
    "east": (1, 0, 0),
    "west": (-1, 0, 0),
}
SIDES = ("right", "left")
FLAT = dict.fromkeys(CubeFace, 1.0)


def _model(**part: Any) -> ModelSpec:
    boxes = [
        {"origin": [1, 2, 3], "size": [3, 5, 4]},
        {"origin": [4, 0, -2], "size": [2, 3, 6], "mirror": True},
    ]
    data = {"parts": [{"name": "thing", "cubes": boxes, **part}]}
    return resolve_model(ModelSpec.model_validate(data), small=True)


def _numbered(model: ModelSpec) -> RGBAImage:
    """An atlas where red is the column and green the row."""
    img = np.full((*model.atlas, 4), 255, dtype=np.uint8)
    img[..., 1], img[..., 0] = np.mgrid[0 : model.atlas[0], 0 : model.atlas[1]]
    return img


def _sorted(points: Any, places: Any) -> Any:
    rows = np.concatenate([np.round(points, 3) + 0.0, places], axis=1)
    return rows[np.lexsort(rows.T[::-1])]


def _json(model: ModelSpec, held: HeldModel) -> dict[str, Any]:
    return item_model(model, hold_model(model, held), "mymod:item/thing")


# --- CA1 -------------------------------------------------------------------------------------
@pytest.mark.parametrize("rotation", [[0, 0, 0], [0, 0, 30], [20, -35, 50]])
def test_every_pixel_is_where_the_model_has_it(rotation: list[float]) -> None:
    model = _model(rotation=rotation, pivot=[2, 1, 0])
    grip = (2.0, 1.0, 3.0)
    data = _json(model, HeldModel(grip=grip))
    points, colors = model_samples(_numbered(model), model, 1, FLAT)
    np.testing.assert_allclose(
        _sorted(points - grip + 8, colors[:, :2]), _sorted(*texels(data, model.atlas)), atol=2e-3
    )
    kind = {"axis", "angle", "origin"} if rotation[0] == 0 else {"x", "y", "z", "origin"}
    if any(rotation):
        assert set(data["elements"][0]["rotation"]) == kind


def test_faces_with_their_own_piece_keep_it() -> None:
    faces = {
        "front": {"uv": [4, 0, 0, 8], "rotation": 90},
        "top": {"uv": [8, 8, 12, 12], "rotation": 270},
        "left": {"uv": [0, 8, 4, 16]},
    }
    cube = {"origin": [0, 0, 0], "size": [8, 4, 4], "faces": faces}
    data = {"texture_width": 32, "texture_height": 16, "parts": [{"name": "a", "cubes": [cube]}]}
    model = ModelSpec.model_validate(data)
    points, places = texels(_json(model, HeldModel(grip=(0, 0, 0))), model.atlas)
    samples, colors = model_samples(_numbered(model), model, 4, FLAT)
    samples = samples + 8
    nearest = [int(((samples - p) ** 2).sum(axis=1).argmin()) for p in points]
    np.testing.assert_allclose(samples[nearest], points, atol=0.2)
    np.testing.assert_array_equal(colors[nearest, :2], places)


@pytest.mark.parametrize("tip", TIPS)
@pytest.mark.parametrize("view", ["thirdperson", "firstperson"])
def test_the_tip_goes_the_same_way_in_both_hands(tip: Any, view: str) -> None:
    """Forward and up, whatever its direction in the model; the left hand mirrors the right."""
    model = _model()
    point = np.array([[8.0, 8.0, 8.0], np.array(TIPS[tip]) * 10 + 8.0])
    display = _json(model, HeldModel(tip=tip))["display"]
    standing = _json(model, HeldModel(tip="up"))["display"]
    up = displayed(np.array([[8.0, 8, 8], [8, 18, 8]]), standing[f"{view}_righthand"])
    size = display[f"{view}_righthand"]["scale"][0] / standing[f"{view}_righthand"]["scale"][0]
    right = displayed(point, display[f"{view}_righthand"])
    left = displayed(point, display[f"{view}_lefthand"], left=True)
    np.testing.assert_allclose(right[1] - right[0], (up[1] - up[0]) * size, atol=1e-3)
    np.testing.assert_allclose(left, right * [-1, 1, 1], atol=1e-3)


def test_the_grip_is_in_the_middle_near_the_base() -> None:
    cube = {"origin": [2, 4, -20], "size": [4, 4, 30]}
    model = resolve_model(ModelSpec.model_validate({"parts": [{"name": "a", "cubes": [cube]}]}))
    assert hold_model(model, HeldModel(tip="north")).grip == (4, 6, 8)
    assert hold_model(model, HeldModel(tip="south")).grip == (4, 6, -18)
    assert hold_model(model, HeldModel(tip="up")).grip == (4, 6, -5)


# --- CA4, CA5 --------------------------------------------------------------------------------
def _pole(length: int) -> ModelSpec:
    cube = {"origin": [0, 0, 0], "size": [2, length, 2]}
    return resolve_model(ModelSpec.model_validate({"parts": [{"name": "a", "cubes": [cube]}]}))


@pytest.mark.parametrize("length", [10, 24, 90])
def test_the_file_only_has_what_the_game_reads(length: int) -> None:
    model = _pole(length)
    data = _json(model, HeldModel())
    assert set(data) == {"textures", "elements", "display"}
    numbers = [n for e in data["elements"] for n in (*e["from"], *e["to"])]
    assert min(numbers) >= -16
    assert max(numbers) <= 32
    for pose in data["display"].values():
        assert set(pose) == {"rotation", "translation", "scale"}
        assert 0 < pose["scale"][0] <= 4
        assert max(map(abs, pose["translation"])) <= 80
    hand = displayed(np.array(data["elements"][0]["to"]), data["display"]["thirdperson_righthand"])
    low = displayed(np.array(data["elements"][0]["from"]), data["display"]["thirdperson_righthand"])
    assert np.linalg.norm(hand - low) == pytest.approx(min(length * 0.85, 24), abs=1.5)


def test_too_large_for_the_game_is_explained() -> None:
    pose = ItemDisplay(rotation=(0, 0, 0), translation=(0, 0, 0), scale=3)
    held = HeldModel(grip=(1, 0, 1), icon="pole", thirdperson=pose)
    with pytest.raises(SpecError, match=r"90 pixels from the grip.*scale of at most 1\.0"):
        hold_model(_pole(90), held)


def test_the_icon_leaves_only_the_hands() -> None:
    hands = {f"{view}_{side}hand" for view in ("thirdperson", "firstperson") for side in SIDES}
    with_icon = _json(_model(), HeldModel(icon="thing"))["display"]
    without = _json(_model(), HeldModel())["display"]
    assert set(with_icon) == hands
    assert set(without) - set(with_icon) == {"gui", "ground", "fixed", "on_shelf"}


@pytest.mark.parametrize("tip", TIPS)
def test_the_inventory_shows_all_of_it(tip: Any) -> None:
    model = _model(rotation=[10, 20, 30])
    data = _json(model, HeldModel(tip=tip))
    points, _ = texels(data, model.atlas)
    seen = displayed(points, data["display"]["gui"])[:, :2]
    assert np.abs(seen).max() < 8
    assert np.ptp(seen, axis=0).max() > 12
