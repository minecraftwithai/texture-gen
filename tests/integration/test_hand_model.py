"""SPEC-031: an item that is 3D in the hand."""

import json
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from PIL import Image
from pydantic import ValidationError

from conftest import GoldenCheck
from helpers.blockbench import box, group, project, write
from texture_gen.application import TextureService
from texture_gen.domain.hand import HeldModel
from texture_gen.domain.spec import TextureSpec

BLADE: dict[str, Any] = {
    "parts": [
        {"name": "handle", "cubes": [{"origin": [-1, 0, -1], "size": [2, 6, 2]}]},
        {"name": "guard", "cubes": [{"origin": [-4, 6, -1], "size": [8, 2, 2]}]},
        {"name": "blade", "cubes": [{"origin": [-2, 8, 0], "size": [4, 16, 1]}]},
    ]
}


def _sword(**changes: Any) -> dict[str, Any]:
    colors = {"handle": "#6b4423", "guard": "#c9a227", "blade": "#b8c4cc"}
    compose = {
        "model": BLADE,
        "materials": {part: {"color": color} for part, color in colors.items()},
        "layers": [{"part": part, "material": part} for part in colors],
    }
    return {"name": "sword", "kind": "item", "mode": "compose", "compose": compose} | changes


def _make(service: TextureService, **changes: Any) -> Any:
    return service.generate(TextureSpec.model_validate(_sword(**changes)))


@pytest.fixture
def service(tmp_path: Path) -> TextureService:
    return TextureService(tmp_path / "out")


# --- CA3 -------------------------------------------------------------------------------------
def test_the_preview_shows_the_model_in_the_hand(
    service: TextureService, golden: GoldenCheck
) -> None:
    result = _make(service)
    with Image.open(result.preview_paths[0]) as img:
        golden("preview/sword_in_hand", np.asarray(img.convert("RGBA")))
    assert result.report.spec is not None
    assert result.report.spec.in_hand == HeldModel()
    assert (result.report.metrics.width, result.report.metrics.height) == (32, 32)
    assert not result.report.issues
    data = json.loads(result.item_model_path.read_text())
    assert result.item_model_path.name == "sword.item.json"
    assert data["textures"]["texture"] == "modid:item/sword"
    assert len(data["elements"]) == 3
    assert result.model_path.name == "sword.bbmodel"


def test_a_flat_pose_is_understood(service: TextureService) -> None:
    pose = {"rotation": [0, -90, 0], "translation": [0, 0, 0], "scale": 1}
    result = _make(service, in_hand={"thirdperson": pose})
    display = json.loads(result.item_model_path.read_text())["display"]
    assert display["thirdperson_righthand"]["scale"] == [1, 1, 1]
    assert _make(service, in_hand="handheld").report.spec.in_hand == HeldModel()


# --- CA2 -------------------------------------------------------------------------------------
def test_the_weapon_of_a_mob_becomes_an_item(service: TextureService, tmp_path: Path) -> None:
    elements = [
        box("head", [-4, 20, -4], [4, 28, 4], [0, 0]),
        box("club", [6, 14, -22], [10, 18, 4], [0, 0]),
    ]
    tree = [group("h", "head", ["head"]), group("c", "club", ["club"])]
    path = write(tmp_path / "ogre.bbmodel", project(elements, tree))
    service.import_model(path, "club3d", parts=("club",))
    layer = {"shape": {"type": "sprite", "name": "club3d"}}
    held = {"grip": [8, 16, 0], "tip": "north", "icon": "club"}
    result = _make(service, compose={"model": "club3d", "layers": [layer]}, in_hand=held)
    (element,) = json.loads(result.item_model_path.read_text())["elements"]
    assert (element["from"], element["to"]) == ([6, 6, -14], [10, 10, 12])


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"kind": "block", "in_hand": {"tip": "up"}}, "only for kind='item'"),
        ({"compare_with": "item/iron_sword"}, "compares flat drawings"),
        ({"animation": {"effects": [{"type": "pulse"}]}}, "not for a 3D item"),
        (
            {
                "compose": {
                    "materials": {"a": {"color": "#f00000"}},
                    "layers": [{"material": "a"}],
                },
                "in_hand": {"grip": [0, 0, 0]},
            },
            "they need compose.model",
        ),
    ],
)
def test_what_a_3d_item_cannot_do(changes: dict[str, Any], message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        TextureSpec.model_validate(_sword(**changes))
