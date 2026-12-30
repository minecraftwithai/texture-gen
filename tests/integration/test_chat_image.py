"""SPEC-032: the image pasted in the chat reaches the tools."""

import base64
import io
import json
import os
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from mcp import Client
from mcp.types import ImageContent, TextContent
from PIL import Image

from helpers.clipboard import FakeScreen
from helpers.vanilla import png_bytes
from texture_gen.adapters.mcp.paths import PathPolicy
from texture_gen.adapters.mcp.server import build_server
from texture_gen.application import TextureService
from texture_gen.domain.types import RGBAImage
from texture_gen.errors import ReferenceImageError
from texture_gen.infra.image_io import load_image

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture(autouse=True)
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """An empty home: the tests never look at the real one."""
    folder = tmp_path / "home"
    (folder / "Downloads").mkdir(parents=True)
    monkeypatch.setattr(Path, "home", lambda: folder)
    return folder


def _drawing() -> RGBAImage:
    """A 16×16 gem enlarged 40 times on a white background."""
    small = np.full((16, 16, 4), 255, dtype=np.uint8)
    small[4:12, 5:11] = (40, 160, 200, 255)
    small[6:9, 6:8] = (170, 230, 240, 255)
    return small.repeat(40, axis=0).repeat(40, axis=1)


def _service(tmp_path: Path, content: dict[str, bytes], **screen: Any) -> TextureService:
    return TextureService(tmp_path / "out", clipboard=FakeScreen(content, **screen).clipboard())


async def _call(service: TextureService, tmp_path: Path, tool: str, **arguments: Any) -> Any:
    allowed = (tmp_path / "out", tmp_path / "home")
    server = build_server(service, PathPolicy(workdir=tmp_path / "out", allowed=allowed))
    async with Client(server) as client:
        return await client.call_tool(tool, arguments)


def _json(result: Any) -> dict[str, Any]:
    assert isinstance(result.content[0], TextContent)
    assert not result.is_error, result.content[0].text
    data: dict[str, Any] = json.loads(result.content[0].text)
    return data


# --- CA1, CA6 --------------------------------------------------------------------------------
async def test_a_pasted_image_is_ready_for_the_other_tools(tmp_path: Path) -> None:
    drawing = _drawing()
    service = _service(tmp_path, {"image/png": png_bytes(drawing)})
    result = await _call(service, tmp_path, "get_chat_image")
    data = _json(result)
    np.testing.assert_array_equal(load_image(Path(data["path"])), drawing)
    assert (data["width"], data["height"]) == (640, 640)
    assert isinstance(result.content[1], ImageContent)
    with Image.open(io.BytesIO(base64.b64decode(result.content[1].data))) as seen:
        assert seen.size == (640, 640)
    folder = tmp_path / "out/_images"
    assert service.chat_image().path == Path(data["path"])
    assert len(list(folder.iterdir())) == 1

    read = await _call(
        service, tmp_path, "import_pixel_art", image_path=data["path"], name="gem", kind="item"
    )
    assert not read.is_error
    analyzed = await _call(service, tmp_path, "analyze_reference", image_path=data["path"])
    assert not analyzed.is_error


async def test_a_copied_file_is_used_where_it_is(tmp_path: Path, home: Path) -> None:
    path = home / "clava.png"
    path.write_bytes(png_bytes(_drawing()))
    service = _service(tmp_path, {"text/uri-list": path.as_uri().encode()})
    assert _json(await _call(service, tmp_path, "get_chat_image"))["path"] == str(path)


async def test_a_copied_file_outside_the_allowed_folders(tmp_path: Path) -> None:
    path = tmp_path / "private.png"
    path.write_bytes(png_bytes(_drawing()))
    service = _service(tmp_path, {"text/uri-list": path.as_uri().encode()})
    result = await _call(service, tmp_path, "get_chat_image")
    assert result.is_error
    assert "not allowed" in result.content[0].text


# --- CA3, CA5 --------------------------------------------------------------------------------
async def test_without_an_image_the_recent_ones_are_listed(tmp_path: Path, home: Path) -> None:
    (home / "Downloads/ogre.png").write_bytes(b"not opened")
    service = _service(tmp_path, {"text/plain": b"secret"})
    result = await _call(service, tmp_path, "get_chat_image")
    data = _json(result)
    assert [image["path"] for image in data["recent"]] == [str(home / "Downloads/ogre.png")]
    assert len(result.content) == 1
    os.utime(home / "Downloads/ogre.png", (0, 0))
    data = _json(await _call(service, tmp_path, "get_chat_image"))
    assert data["recent"] == []
    assert "ask the user" in data["notes"][0]


async def test_without_the_program_it_says_what_to_install(tmp_path: Path) -> None:
    service = _service(tmp_path, {}, programs=())
    notes = _json(await _call(service, tmp_path, "get_chat_image"))["notes"]
    assert "wl-clipboard" in notes[0]


def test_a_damaged_image_leaves_nothing_behind(tmp_path: Path) -> None:
    service = _service(tmp_path, {"image/png": b"\x89PNG broken"})
    with pytest.raises(ReferenceImageError):
        service.chat_image()
    assert list((tmp_path / "out/_images").iterdir()) == []
