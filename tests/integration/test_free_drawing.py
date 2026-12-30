"""SPEC-022 on disk: per-face files, edits that stay, and specs that reproduce the texture."""

from pathlib import Path
from typing import Any

import numpy as np
import pytest
from PIL import Image

from helpers.compose import GEM_ITEM
from helpers.grid import GEM_LEGEND, GEM_ROWS, drawn, grass_block, grid_gem
from texture_gen.application import TextureService
from texture_gen.domain.patch import PixelEdit
from texture_gen.domain.report import TextureResult
from texture_gen.domain.spec import TextureSpec
from texture_gen.errors import GenerationError

GREEN = (0, 255, 0, 255)


@pytest.fixture
def service(tmp_path: Path) -> TextureService:
    return TextureService(workdir=tmp_path / "out")


def _generate(service: TextureService, data: dict[str, Any]) -> TextureResult:
    return service.generate(TextureSpec.model_validate(data))


def _pixels(path: Path) -> np.ndarray:
    with Image.open(path) as img:
        return np.asarray(img.convert("RGBA"))


def _saved(result: TextureResult, name: str) -> TextureSpec:
    path = result.texture_paths[0].parent / f"{name}.spec.json"
    return TextureSpec.model_validate_json(path.read_text(encoding="utf-8"))


def _edit(x: int, y: int, color: str = "#00ff00") -> PixelEdit:
    return PixelEdit.model_validate({"x": x, "y": y, "color": color})


def test_a_block_with_faces_writes_a_file_per_face(service: TextureService) -> None:
    result = _generate(service, grass_block())
    assert [path.name for path in result.texture_paths] == [
        "purple_grass_top.png", "purple_grass_bottom.png", "purple_grass_side.png",
    ]  # fmt: skip


def test_patches_survive_generating_again(service: TextureService) -> None:
    """CA8."""
    texture = _generate(service, grid_gem()).texture_paths[0]
    service.patch(texture, [_edit(7, 7), _edit(0, 0)])
    patched = service.patch(texture, [_edit(0, 0, "transparent"), _edit(8, 8)])
    before = texture.read_bytes()
    spec = _saved(patched, "ruby")
    assert sum(len(edits) for edits in spec.edits.values()) == 4
    service.generate(spec)
    assert texture.read_bytes() == before
    expected = drawn(GEM_ROWS, GEM_LEGEND, 16, 4, 4)
    expected[7, 7] = expected[8, 8] = GREEN
    assert np.array_equal(_pixels(texture), expected)


def test_patches_go_to_their_face(service: TextureService) -> None:
    result = _generate(service, grass_block())
    top, _, side = result.texture_paths
    untouched = top.read_bytes()
    service.patch(side, [_edit(3, 9)])
    service.generate(_saved(result, "purple_grass"))
    assert tuple(_pixels(side)[9, 3]) == GREEN
    assert top.read_bytes() == untouched


def test_edits_come_after_the_retouching(service: TextureService) -> None:
    data = GEM_ITEM | {"edits": {"all": [{"x": 0, "y": 0, "color": "#00ff00"}]}}
    assert tuple(_pixels(_generate(service, data).texture_paths[0])[0, 0]) == GREEN


def test_bad_edits_are_errors(service: TextureService) -> None:
    pixel = {"x": 0, "y": 0, "color": "#00ff00"}
    with pytest.raises(GenerationError, match=r"edits.*'top'.*this texture has: 'all'"):
        _generate(service, grid_gem(edits={"top": [pixel]}))
    with pytest.raises(GenerationError, match=r"\(16, 0\) is outside"):
        _generate(service, grid_gem(edits={"all": [pixel | {"x": 16}]}))


def _rect(x: int, y: int, width: int, height: int, material: str) -> dict[str, Any]:
    shape = {"type": "rect", "x": x, "y": y, "width": width, "height": height}
    return {"shape": shape, "material": material}


def _notched(order: tuple[str, ...]) -> dict[str, Any]:
    """The pixel under the notch touches one inner pixel of each material: a tie."""
    colors = {"red": "#c02020", "blue": "#2040c0", "green": "#20a040"}
    return {
        "name": "notched",
        "kind": "item",
        "mode": "compose",
        "compose": {
            "materials": {name: {"color": colors[name]} for name in order},
            "layers": [
                _rect(2, 2, 6, 12, "red"),
                _rect(8, 2, 6, 12, "blue"),
                _rect(8, 4, 1, 9, "green"),
                {"shape": {"type": "pixels", "points": [[8, 2]]}, "erase": True},
            ],
        },
    }


def test_the_saved_spec_keeps_the_order_of_the_materials(service: TextureService) -> None:
    """CA9: ties in the outline go to the first material, so the order is part of the spec."""
    result = _generate(service, _notched(("red", "blue", "green")))
    texture = result.texture_paths[0]
    before = texture.read_bytes()
    service.generate(_saved(result, "notched"))
    assert texture.read_bytes() == before
    _generate(service, _notched(("blue", "green", "red")))
    assert texture.read_bytes() != before, "the example has no tie to break"
