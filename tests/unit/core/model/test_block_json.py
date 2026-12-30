"""SPEC-037: a model as a block of the game."""

from typing import Any

import numpy as np
import pytest

from helpers.item_model import texels
from texture_gen.core.model import (
    block_model,
    check_block,
    overhang,
    particle_texture,
    plant_model,
    resolve_model,
)
from texture_gen.core.preview.model3d import model_samples
from texture_gen.domain.model import CubeFace, ModelSpec
from texture_gen.domain.types import RGBAImage
from texture_gen.errors import SpecError

FLAT = dict.fromkeys(CubeFace, 1.0)


def _model(*parts: dict[str, Any]) -> ModelSpec:
    named = [{"name": f"p{i}", **part} for i, part in enumerate(parts)]
    return resolve_model(ModelSpec.model_validate({"parts": named}), small=True)


def _box(origin: list[float], size: list[float], **part: Any) -> dict[str, Any]:
    return {"cubes": [{"origin": origin, "size": size}], **part}


def _numbered(model: ModelSpec) -> RGBAImage:
    img = np.full((*model.atlas, 4), 255, dtype=np.uint8)
    img[..., 1], img[..., 0] = np.mgrid[0 : model.atlas[0], 0 : model.atlas[1]]
    return img


def _sorted(points: Any, places: Any) -> Any:
    rows = np.concatenate([np.round(points, 3) + 0.0, places], axis=1)
    return rows[np.lexsort(rows.T[::-1])]


def _json(model: ModelSpec) -> Any:
    return block_model(model, "a:block/b", "a:block/b_particle")


# --- CA1 -------------------------------------------------------------------------------------
@pytest.mark.parametrize(
    "part",
    [
        _box([1, 0, 2], [6, 4, 8]),
        _box([1, 0, 2], [2, 3, 2], mirror_as="other"),
        _box([2, 0, 2], [2, 3, 2], repeat={"count": 3, "step": [0, 3, 0]}),
        _box([4, 2, 5], [3, 5, 2], rotation=[0, 0, 22.5], pivot=[8, 2, 8]),
    ],
)
def test_the_file_shows_what_the_preview_shows(part: dict[str, Any]) -> None:
    model = _model(part)
    points, colors = model_samples(_numbered(model), model, 1, FLAT)
    np.testing.assert_allclose(
        _sorted(*texels(_json(model), model.atlas)), _sorted(points, colors[:, :2]), atol=2e-3
    )


# --- CA2 -------------------------------------------------------------------------------------
@pytest.mark.parametrize("seed", range(20))
def test_only_faces_on_the_border_are_hidden_by_neighbors(seed: int) -> None:
    rng = np.random.default_rng(seed)
    low = rng.choice([-2, 0, 3, 8], 3)
    high = rng.choice([9, 16, 18], 3)
    model = _model(_box(low.tolist(), (high - low).tolist()))
    (element,) = _json(model)["elements"]
    inside = (low >= 0) & (high <= 16)
    expected = {}
    names = (("west", "east"), ("down", "up"), ("north", "south"))
    for axis, (first, second) in enumerate(names):
        if np.delete(inside, axis).all():
            expected |= {first: low[axis] == 0, second: high[axis] == 16}
    hidden = {name for name, face in element["faces"].items() if "cullface" in face}
    assert hidden == {name for name, on_it in expected.items() if on_it}
    assert all(face.get("cullface", name) == name for name, face in element["faces"].items())


def test_a_turned_box_is_never_hidden() -> None:
    data = _json(_model(_box([0, 0, 0], [16, 16, 16], rotation=[0, 22.5, 0], pivot=[8, 0, 8])))
    assert not any("cullface" in face for face in data["elements"][0]["faces"].values())


# --- CA6 -------------------------------------------------------------------------------------
def test_the_limits_of_the_game() -> None:
    check_block(_model(_box([-16, 0, 0], [48, 16, 16])))
    with pytest.raises(SpecError, match=r"'p1'.*between -16 and 32"):
        check_block(_model(_box([0, 0, 0], [4, 4, 4]), _box([0, 30, 0], [4, 4, 4])))


def test_a_block_that_leaves_its_place() -> None:
    assert overhang(_model(_box([0, 0, 0], [16, 16, 16]))) is None
    tall = _model(_box([0, 0, 0], [16, 24, 16]))
    assert overhang(tall) == ((0, 0, 0), (16, 24, 16))
    data = _json(tall)
    assert data["display"]["gui"]["scale"][0] == pytest.approx(0.625 * 16 / 24, abs=1e-4)
    assert "display" not in _json(_model(_box([0, 0, 0], [16, 16, 16])))


def test_what_flies_is_the_largest_face() -> None:
    model = _model(_box([0, 0, 0], [16, 4, 8]))
    atlas = np.zeros((*model.atlas, 4), dtype=np.uint8)
    u, v = model.parts[0].cubes[0].layout
    atlas[v : v + 8, u + 8 : u + 24] = (10, 20, 30, 255)  # the top, 16x8
    piece = particle_texture(atlas, model)
    assert piece.shape == (16, 16, 4)
    assert (piece == (10, 20, 30, 255)).all()


# --- SPEC-038 --------------------------------------------------------------------------------
def test_the_blades_of_each_shape() -> None:
    drawing = np.full((16, 16, 4), 255, dtype=np.uint8)
    spans = {}
    for shape in ("cross", "crop", "flat", "wall"):
        points, _ = model_samples(drawing, plant_model(shape, (16, 16)), 8)
        spans[shape] = (points.min(axis=0).round(1).tolist(), points.max(axis=0).round(1).tolist())
    assert spans["cross"] == ([0.8, 0.1, 0.8], [15.2, 15.9, 15.2])
    assert spans["crop"][0][1] == pytest.approx(-0.9)
    assert spans["flat"] == ([0.1, 0.2, 0.1], [15.9, 0.2, 15.9])
    assert spans["wall"][0][2] == spans["wall"][1][2] == pytest.approx(15.2)
