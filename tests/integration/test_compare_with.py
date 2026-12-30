"""SPEC-023 CA5: the result next to a game texture in the preview."""

from pathlib import Path
from typing import Any

import numpy as np
import pytest
from PIL import Image
from pydantic import ValidationError

from helpers.grid import grid_bricks, grid_gem
from helpers.vanilla import install
from texture_gen.application import TextureService
from texture_gen.domain.patch import PixelEdit
from texture_gen.domain.spec import TextureSpec
from texture_gen.errors import GenerationError
from texture_gen.infra.vanilla import VanillaLibrary


@pytest.fixture
def service(tmp_path: Path) -> TextureService:
    install(tmp_path / "mc", "1.0", "2020-01-01T00:00:00+00:00")
    library = VanillaLibrary(tmp_path / "mc", tmp_path / "cache")
    return TextureService(tmp_path / "out", vanilla=library)


def _height(path: Path) -> int:
    with Image.open(path) as img:
        return img.height


@pytest.mark.parametrize(
    ("data", "game"),
    [(grid_gem(), "item/diamond_sword"), (grid_bricks(), "block/stone")],
)
def test_the_preview_gets_a_row_and_the_texture_stays(
    service: TextureService, data: dict[str, Any], game: str
) -> None:
    plain = service.generate(TextureSpec.model_validate(data))
    texture, height = plain.texture_paths[0].read_bytes(), _height(plain.preview_paths[0])
    compared = service.generate(TextureSpec.model_validate(data | {"compare_with": game}))
    assert compared.texture_paths[0].read_bytes() == texture
    assert compared.report.metrics == plain.report.metrics
    assert _height(compared.preview_paths[0]) > height


def test_a_patch_keeps_the_comparison(service: TextureService) -> None:
    spec = TextureSpec.model_validate(grid_gem(compare_with="item/diamond_sword"))
    result = service.generate(spec)
    height = _height(result.preview_paths[0])
    edit = PixelEdit.model_validate({"x": 7, "y": 7, "color": "#00ff00"})
    patched = service.patch(result.texture_paths[0], [edit])
    assert _height(patched.preview_paths[0]) == height
    with Image.open(patched.texture_paths[0]) as img:
        assert tuple(np.asarray(img)[7, 7]) == (0, 255, 0, 255)


def test_an_unknown_game_texture_is_an_error(service: TextureService) -> None:
    spec = TextureSpec.model_validate(grid_gem(compare_with="item/ruby_sword"))
    with pytest.raises(GenerationError, match="ruby_sword"):
        service.generate(spec)


@pytest.mark.parametrize("change", [{"compare_with": "entity/cow/cow"}, {"compare_with": "sword"}])
def test_bad_names_are_refused(change: dict[str, Any]) -> None:
    with pytest.raises(ValidationError, match="compare_with"):
        TextureSpec.model_validate(grid_gem(**change))


def test_entities_take_no_comparison() -> None:
    compose = {
        "model": "creeper",
        "materials": {"moss": {"color": "#5f7f3a"}},
        "layers": [{"part": "head", "material": "moss"}],
    }
    data = {"name": "mob", "kind": "entity", "mode": "compose", "compose": compose}
    with pytest.raises(ValidationError, match="only for items and blocks"):
        TextureSpec.model_validate(data | {"compare_with": "item/diamond_sword"})
