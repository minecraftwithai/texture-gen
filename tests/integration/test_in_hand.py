"""SPEC-024: ``in_hand`` through the service."""

from pathlib import Path
from typing import Any

import pytest
from PIL import Image
from pydantic import ValidationError

from helpers.grid import grid_bricks, grid_gem
from texture_gen.application import TextureService
from texture_gen.domain.patch import PixelEdit
from texture_gen.domain.spec import TextureSpec

CUSTOM = {"thirdperson": {"rotation": [0, -90, 35], "translation": [0, 3.5, 1], "scale": 1.6}}


def _height(path: Path) -> int:
    with Image.open(path) as img:
        return img.height


@pytest.mark.parametrize("pose", ["handheld", "generated", CUSTOM])
def test_the_preview_gets_a_row_the_texture_stays_and_a_patch_keeps_it(
    tmp_path: Path, pose: Any
) -> None:
    service = TextureService(tmp_path)
    plain = service.generate(TextureSpec.model_validate(grid_gem()))
    texture, height = plain.texture_paths[0].read_bytes(), _height(plain.preview_paths[0])
    held = service.generate(TextureSpec.model_validate(grid_gem(in_hand=pose)))
    taller = _height(held.preview_paths[0])
    assert held.texture_paths[0].read_bytes() == texture
    assert held.report.metrics == plain.report.metrics
    assert taller > height
    edit = PixelEdit.model_validate({"x": 7, "y": 7, "color": "#00ff00"})
    assert _height(service.patch(held.texture_paths[0], [edit]).preview_paths[0]) == taller


def _mob() -> dict[str, Any]:
    vanilla = {"texture": "entity/zombie/zombie", "recolor": [{"to": "#5f7f3a"}]}
    return {"name": "mob", "kind": "entity", "mode": "vanilla", "vanilla": vanilla}


@pytest.mark.parametrize("data", [grid_bricks(), _mob()])
def test_only_items_go_in_the_hand(data: dict[str, Any]) -> None:
    TextureSpec.model_validate(data)
    with pytest.raises(ValidationError, match="only for kind='item'"):
        TextureSpec.model_validate(data | {"in_hand": "handheld"})
