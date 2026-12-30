"""Import, edit and generate through the service and the MCP server (SPEC-025: CA6, CA7)."""

import json
import shutil
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from mcp import Client
from mcp.types import ImageContent, TextContent
from PIL import Image

from helpers.sprite import club, enlarged, pixels_of
from helpers.vanilla import fake_sword, install
from texture_gen.adapters.mcp.paths import PathPolicy
from texture_gen.adapters.mcp.server import build_server
from texture_gen.application import TextureService
from texture_gen.domain.spec import TextureSpec
from texture_gen.domain.types import TextureKind
from texture_gen.errors import SpecError
from texture_gen.infra.vanilla import VanillaLibrary


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def service(tmp_path: Path) -> TextureService:
    game = tmp_path / "game"
    install(game, "1.21.4", "2024-12-03T10:00:00+00:00")
    library = VanillaLibrary.from_env(
        {"TEXGEN_MINECRAFT_DIR": str(game), "TEXGEN_CACHE_DIR": str(tmp_path / "cache")}
    )
    return TextureService(tmp_path / "work", vanilla=library)


@pytest.fixture
def image(tmp_path: Path) -> Path:
    path = tmp_path / "club.png"
    Image.fromarray(enlarged(pixels_of(club()), 13.4, uneven=0.08, noise=2.0)).save(path)
    return path


def _spec(shape: dict[str, Any], size: int = 32) -> TextureSpec:
    layer = {"shape": {"type": "sprite", **shape}}
    data = {"name": "new_club", "kind": "item", "mode": "compose", "size": size}
    return TextureSpec.model_validate({**data, "compose": {"layers": [layer]}})


def _pixels(path: Path) -> np.ndarray:
    return np.array(Image.open(path).convert("RGBA"))


def test_saved_spec_does_not_need_the_sprite(service: TextureService, image: Path) -> None:
    found = service.import_pixel_art(image, "club")
    assert [s.name for s in found.sprites] == ["club"]
    assert found.preview_path.is_file()
    result = service.generate(_spec({"name": "club", "straighten": True}))
    before = result.texture_paths[0].read_bytes()
    saved = result.texture_paths[0].with_name("new_club.spec.json").read_text(encoding="utf-8")
    assert '"sprite"' not in saved
    shutil.rmtree(found.preview_path.parent)
    again = service.generate(TextureSpec.model_validate_json(saved))
    assert again.texture_paths[0].read_bytes() == before


def test_game_texture_as_text_and_as_a_sprite(service: TextureService) -> None:
    info = service.vanilla_texture("item/diamond_sword")
    assert info.drawing is not None
    assert np.array_equal(pixels_of(info.drawing), fake_sword())
    result = service.generate(_spec({"name": "item/diamond_sword"}, size=16))
    assert np.array_equal(_pixels(result.texture_paths[0]), fake_sword())
    assert service.vanilla_texture("entity/test_mob/test_mob").drawing is None


def test_unknown_sprite_lists_the_known_ones(service: TextureService, image: Path) -> None:
    service.import_pixel_art(image, "club")
    with pytest.raises(SpecError, match=r"'clob' \(club\)"):
        service.generate(_spec({"name": "clob"}))


@pytest.mark.parametrize(
    ("bad", "message"),
    [({"name": "../x"}, "snake_case"), ({"colors": 1}, "colors"), ({"pixels": 300}, "pixels")],
)
def test_bad_arguments(
    service: TextureService, image: Path, bad: dict[str, Any], message: str
) -> None:
    with pytest.raises(SpecError, match=message):
        service.import_pixel_art(**{"image": image, "name": "club", **bad})


def test_block_is_taken_whole(service: TextureService, tmp_path: Path) -> None:
    path = tmp_path / "block.png"
    Image.fromarray(np.full((160, 160, 4), 200, dtype=np.uint8) | 255).save(path)
    (sprite,) = service.import_pixel_art(path, "wall", TextureKind.BLOCK).sprites
    assert set("".join(sprite.rows)) == {"a"}


@pytest.mark.anyio
async def test_through_mcp(service: TextureService, image: Path, tmp_path: Path) -> None:
    policy = PathPolicy(workdir=tmp_path / "work", allowed=(tmp_path,))
    async with Client(build_server(service, policy)) as client:
        arguments = {"image_path": str(image), "name": "club"}
        result = await client.call_tool("import_pixel_art", arguments)
        text, sheet = result.content
        assert isinstance(text, TextContent)
        assert isinstance(sheet, ImageContent)
        (sprite,) = json.loads(text.text)["sprites"]
        assert (sprite["width"], sprite["height"]) == (club().width, club().height)
        assert len(sprite["rows"]) == sprite["height"]
        spec = _spec({"name": "club"}).model_dump(mode="json")
        drawn = await client.call_tool("generate_texture", {"spec": spec})
        assert not drawn.is_error


def test_a_sprite_larger_than_the_texture_says_what_to_do(
    service: TextureService, image: Path
) -> None:
    service.import_pixel_art(image, "club")
    with pytest.raises(SpecError, match=r"larger than the 16x16 texture.*pixels=16"):
        service.generate(_spec({"name": "club"}).model_copy(update={"size": 16}))
