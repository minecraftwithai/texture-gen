"""``texgen-mcp`` through the MCP client (SPEC-013: CA1 to CA4)."""

import base64
import json
import os
import sys
from pathlib import Path
from typing import Any

import pytest
from mcp import Client
from mcp.client.stdio import StdioServerParameters
from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult, ImageContent, TextContent
from PIL import Image

from fixtures.images import synthetic_sword
from helpers.blockbench import box, group, project, write
from helpers.screen import PIECES, FontLibrary
from helpers.specs import block_compose
from texture_gen.adapters.mcp.paths import PathPolicy
from texture_gen.adapters.mcp.server import build_server
from texture_gen.application import TextureService

pytestmark = pytest.mark.anyio

TOOLS = {
    "get_spec_schema",
    "list_palettes",
    "generate_texture",
    "convert_image",
    "patch_texture",
    "preview_screen",
    "validate_texture",
    "list_vanilla_textures",
    "get_vanilla_texture",
    "download_minecraft",
    "analyze_reference",
    "export_texture",
    "get_chat_image",
    "import_model",
    "import_pixel_art",
    "list_models",
    "get_drawing_guide",
}
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
ORE: dict[str, Any] = {
    "name": "cyan_ore",
    "kind": "block",
    "mode": "compose",
    "seed": 42,
    "compose": block_compose(),
}


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def dirs(tmp_path: Path) -> tuple[Path, Path]:
    work, home = tmp_path / "work", tmp_path / "home"
    work.mkdir()
    home.mkdir()
    return work, home


@pytest.fixture
def server(dirs: tuple[Path, Path]) -> MCPServer:
    work, home = dirs
    return build_server(TextureService(work), PathPolicy(workdir=work, allowed=(work, home)))


@pytest.fixture
def sword(dirs: tuple[Path, Path]) -> Path:
    path = dirs[1] / "refs" / "sword.png"
    path.parent.mkdir()
    Image.fromarray(synthetic_sword(256)).save(path)
    return path


def _text(result: CallToolResult) -> str:
    block = result.content[0]
    assert isinstance(block, TextContent)
    return block.text


def _check_preview(result: CallToolResult) -> dict[str, Any]:
    assert not result.is_error, _text(result)
    text, image = result.content
    assert isinstance(text, TextContent)
    assert isinstance(image, ImageContent)
    assert image.mime_type == "image/png"
    assert base64.b64decode(image.data).startswith(PNG_SIGNATURE)
    summary: dict[str, Any] = json.loads(text.text)
    expected = {"passed", "metrics", "issues", "texture_paths", "preview_path"}
    assert set(summary) - {"model_path"} == expected  # model_path: entities (SPEC-021)
    return summary


# --------------------------------------------------------------------------- CA1


async def test_lists_the_tools_and_instructions(server: MCPServer) -> None:
    async with Client(server) as client:
        tools = await client.list_tools()
        assert {tool.name for tool in tools.tools} == TOOLS
        assert all(tool.description for tool in tools.tools)
        assert client.instructions is not None
        assert "generate_texture" in client.instructions


async def test_stdio_server_answers_list_tools(tmp_path: Path) -> None:
    params = StdioServerParameters(
        command=sys.executable,
        args=["-c", "from texture_gen.adapters.mcp.server import main; main([])"],
        env={**os.environ, "TEXGEN_WORKDIR": str(tmp_path)},
    )
    async with Client(params) as client:
        tools = await client.list_tools()
    assert {tool.name for tool in tools.tools} == TOOLS


# --------------------------------------------------------------------------- CA2


async def test_generate_returns_text_and_png(server: MCPServer, dirs: tuple[Path, Path]) -> None:
    async with Client(server) as client:
        result = await client.call_tool("generate_texture", {"spec": ORE})
    summary = _check_preview(result)
    folder = dirs[0] / "cyan_ore"
    assert summary["texture_paths"] == [str(folder / "cyan_ore.png")]
    assert summary["preview_path"] == str(folder / "cyan_ore_preview.png")
    assert summary["passed"] is True


async def test_convert_patch_and_validate(server: MCPServer, sword: Path) -> None:
    async with Client(server) as client:
        converted = await client.call_tool(
            "convert_image",
            {"image_path": str(sword), "kind": "item", "name": "ember_sword", "max_colors": 5},
        )
        texture = _check_preview(converted)["texture_paths"][0]
        patched = await client.call_tool(
            "patch_texture",
            {"texture_path": texture, "edits": [{"x": 0, "y": 0, "color": "transparent"}]},
        )
        _check_preview(patched)
        validated = await client.call_tool(
            "validate_texture", {"texture_path": texture, "kind": "item"}
        )
    assert not validated.is_error
    report = json.loads(_text(validated))
    assert report["metrics"]["coverage"] is not None


async def test_catalog_tools(server: MCPServer) -> None:
    async with Client(server) as client:
        schema = json.loads(_text(await client.call_tool("get_spec_schema", {})))
        guide = _text(await client.call_tool("get_drawing_guide", {}))
        palettes = json.loads(_text(await client.call_tool("list_palettes", {})))
    assert "name" in schema["properties"]
    assert guide.startswith("# Drawing guide")
    assert "vanilla_stone" in {p["name"] for p in palettes["palettes"]}


# --------------------------------------------------------------------------- CA3


async def test_invalid_spec_names_the_field(server: MCPServer) -> None:
    spec = {key: value for key, value in ORE.items() if key != "compose"}
    async with Client(server) as client:
        result = await client.call_tool("generate_texture", {"spec": spec})
    assert result.is_error
    assert "compose" in _text(result)


async def test_domain_errors_reach_the_model(server: MCPServer) -> None:
    grid = {"shape": {"type": "grid", "rows": ["k" * 17]}}
    spec = {**ORE, "compose": {"legend": {"k": "#102030"}, "layers": [grid]}}
    async with Client(server) as client:
        result = await client.call_tool("generate_texture", {"spec": spec})
    assert result.is_error
    assert "layers[0]: the grid is 17x1" in _text(result)
    assert "Traceback" not in _text(result)


# --------------------------------------------------------------------------- CA4


async def test_paths_outside_the_allowed_dirs_are_refused(
    server: MCPServer, tmp_path: Path
) -> None:
    outside = tmp_path / "outside.png"
    Image.fromarray(synthetic_sword(64)).save(outside)
    reference = {
        "name": "ember_sword",
        "kind": "item",
        "mode": "reference",
        "reference": {"path": str(outside)},
        "palette": {"extract": True},
    }
    async with Client(server) as client:
        calls = [
            await client.call_tool(
                "convert_image", {"image_path": str(outside), "kind": "item", "name": "x"}
            ),
            await client.call_tool("generate_texture", {"spec": reference}),
            await client.call_tool(
                "validate_texture", {"texture_path": "../outside.png", "kind": "item"}
            ),
            await client.call_tool("patch_texture", {"texture_path": str(outside), "edits": []}),
        ]
    for result in calls:
        assert result.is_error
        assert "not allowed" in _text(result)


# --------------------------------------------------------------------------- vanilla (SPEC-016)


@pytest.fixture
def vanilla_server(tmp_path: Path, dirs: tuple[Path, Path]) -> MCPServer:
    from helpers.vanilla import install  # noqa: PLC0415
    from texture_gen.infra.vanilla import VanillaLibrary  # noqa: PLC0415

    data = install(tmp_path / ".minecraft", "1.0", "2020-01-01T00:00:00+00:00")
    install(tmp_path / ".minecraft", "2.0", "2021-01-01T00:00:00+00:00", jar=False, data=data)
    library = VanillaLibrary(tmp_path / ".minecraft", tmp_path / "cache", fetch=lambda url: data)
    work, home = dirs
    service = TextureService(work, vanilla=library)
    return build_server(service, PathPolicy(workdir=work, allowed=(work, home)))


async def test_vanilla_tools(vanilla_server: MCPServer) -> None:
    async with Client(vanilla_server) as client:
        tools = {tool.name: tool for tool in (await client.list_tools()).tools}
        assert {"list_vanilla_textures", "get_vanilla_texture", "download_minecraft"} <= set(tools)
        assert "Ask the user" in (tools["download_minecraft"].description or "")
        assert client.instructions is not None
        assert "vanilla" in client.instructions

        listing = json.loads(
            _text(await client.call_tool("list_vanilla_textures", {"contains": "sword"}))
        )
        assert listing == {"version": "1.0", "count": 1, "textures": ["item/diamond_sword"]}

        texture = await client.call_tool("get_vanilla_texture", {"texture": "block/diamond_ore"})
        assert not texture.is_error, _text(texture)
        _, image = texture.content
        assert isinstance(image, ImageContent)
        assert json.loads(_text(texture))["colors"]

        made = await client.call_tool(
            "generate_texture",
            {
                "spec": {
                    "name": "ruby_ore",
                    "kind": "block",
                    "mode": "vanilla",
                    "vanilla": {
                        "texture": "block/diamond_ore",
                        "base": "block/stone",
                        "recolor": [{"to": "#d01c3a"}],
                    },
                }
            },
        )
        _check_preview(made)

        downloaded = json.loads(
            _text(await client.call_tool("download_minecraft", {"version": "2.0"}))
        )
        assert downloaded["version"] == "2.0"


async def test_entity_tools(vanilla_server: MCPServer, sword: Path) -> None:
    """SPEC-017 CA8."""
    async with Client(vanilla_server) as client:
        assert client.instructions is not None
        assert "entity/" in client.instructions
        assert "spawn_egg" in client.instructions

        listing = json.loads(
            _text(await client.call_tool("list_vanilla_textures", {"kind": "entity"}))
        )
        assert listing["textures"] == ["entity/test_mob/test_mob"]

        made = await client.call_tool(
            "generate_texture",
            {
                "spec": {
                    "name": "ruby_mob",
                    "kind": "entity",
                    "mode": "vanilla",
                    "vanilla": {
                        "texture": "entity/test_mob/test_mob",
                        "recolor": [{"source": "#57a83a", "to": "#b0283a"}],
                    },
                }
            },
        )
        _check_preview(made)
        path = json.loads(_text(made))["texture_paths"][0]

        validated = json.loads(
            _text(
                await client.call_tool("validate_texture", {"texture_path": path, "kind": "entity"})
            )
        )
        assert validated["metrics"]["width"] == 64

        refused = await client.call_tool(
            "convert_image", {"image_path": str(sword), "kind": "entity", "name": "mob"}
        )
        assert refused.is_error
        assert "mode='vanilla'" in _text(refused)


async def test_missing_vanilla_texture_is_a_tool_error(vanilla_server: MCPServer) -> None:
    async with Client(vanilla_server) as client:
        result = await client.call_tool("get_vanilla_texture", {"texture": "block/ruby_ore"})
    assert result.is_error
    assert "list_vanilla_textures" in _text(result)


async def test_compose_through_mcp(server: MCPServer) -> None:
    """SPEC-018 CA9."""
    from helpers.compose import GEM_ITEM  # noqa: PLC0415

    async with Client(server) as client:
        assert client.instructions is not None
        assert "mode='compose'" in client.instructions
        assert "vanilla:block/" in client.instructions
        made = await client.call_tool("generate_texture", {"spec": GEM_ITEM})
        _check_preview(made)
        assert json.loads(_text(made))["passed"]


async def test_analyze_reference_tool(server: MCPServer, dirs: tuple[Path, Path]) -> None:
    """SPEC-019 CA2."""
    from helpers.reference import guided_item, save_reference  # noqa: PLC0415

    path = save_reference(dirs[1] / "refs")
    async with Client(server) as client:
        assert client.instructions is not None
        assert "analyze_reference" in client.instructions
        result = await client.call_tool("analyze_reference", {"image_path": str(path)})
        assert not result.is_error, _text(result)
        text, image = result.content
        assert isinstance(text, TextContent)
        assert isinstance(image, ImageContent)
        assert base64.b64decode(image.data).startswith(PNG_SIGNATURE)
        data = json.loads(text.text)
        assert [c["index"] for c in data["colors"]] == [0, 1]
        made = await client.call_tool("generate_texture", {"spec": guided_item(path)})
        _check_preview(made)
        assert "reference_distance" in json.loads(_text(made))["metrics"]
        outside = await client.call_tool("analyze_reference", {"image_path": "/etc/hosts"})
        assert outside.is_error


async def test_list_models_tool(server: MCPServer) -> None:
    """SPEC-020 CA8."""
    from helpers.entity import frost_creeper  # noqa: PLC0415

    async with Client(server) as client:
        assert client.instructions is not None
        assert "compose.model" in client.instructions
        result = await client.call_tool("list_models", {})
        assert not result.is_error, _text(result)
        models = json.loads(_text(result))
        assert [m["name"] for m in models] == [
            "armor_full",
            "armor_leggings",
            "armor_outer",
            "creeper",
            "iron_golem",
            "zombie",
        ]
        assert models[0]["parts"][0]["cubes"][0]["faces"]["front"] == [8, 8, 8, 8]
        made = await client.call_tool("generate_texture", {"spec": frost_creeper()})
        summary = _check_preview(made)
        assert any(path.endswith("_emissive.png") for path in summary["texture_paths"])
        assert "uv_coverage" in summary["metrics"]
        assert summary["model_path"].endswith("frost_creeper.bbmodel")


# --------------------------------------------------------------------------- SPEC-010, 030, 031


async def test_from_a_blockbench_model_to_the_mod(
    server: MCPServer, dirs: tuple[Path, Path]
) -> None:
    """Import a part, paint it as a 3D item, export it: only with the tools."""
    club = box("club", [6, 14, -22], [10, 18, 4], [0, 0])
    path = write(dirs[1] / "ogre.bbmodel", project([club], [group("c", "club", ["club"])]))
    mod = dirs[1] / "mod/src/main/resources"
    mod.mkdir(parents=True)
    spec = {
        "name": "club_in_hand",
        "kind": "item",
        "mode": "compose",
        "compose": {
            "model": "club3d",
            "layers": [{"shape": {"type": "sprite", "name": "club3d"}}],
        },
        "in_hand": {"grip": [8, 16, 0], "tip": "north"},
    }
    async with Client(server) as client:
        imported = await client.call_tool(
            "import_model", {"model_path": str(path), "name": "club3d", "parts": ["club"]}
        )
        data = json.loads(_text(imported))
        assert data["parts"] == [
            {"name": "club", "from": [6, 14, -22], "to": [10, 18, 4], "boxes": 1}
        ]
        listed = json.loads(_text(await client.call_tool("list_models", {"name": "club3d"})))
        assert "club3d" in json.dumps(listed)
        made = await client.call_tool("generate_texture", {"spec": spec})
        assert json.loads(_text(made))["item_model_path"].endswith("club_in_hand.item.json")
        target = {"name": "club_in_hand", "modid": "ogremod", "mod_path": str(dirs[1] / "mod")}
        exported = json.loads(_text(await client.call_tool("export_texture", target)))
        assert exported["mod"] == str(mod)
        assert exported["created"] == [
            f"assets/ogremod/{name}"
            for name in (
                "textures/item/club_in_hand.png",
                "models/item/club_in_hand.json",
                "items/club_in_hand.json",
                "lang/en_us.json",
            )
        ]
        outside = await client.call_tool("export_texture", {**target, "mod_path": "/etc"})
        assert outside.is_error
        assert "not allowed" in _text(outside)


async def test_a_screen_from_its_pieces(dirs: tuple[Path, Path]) -> None:
    """SPEC-042: the pieces, the screen, another moment of it, and the file in the mod."""
    work, home = dirs
    service = TextureService(work, vanilla=FontLibrary(home / "none"))
    server = build_server(service, PathPolicy(workdir=work, allowed=(work, home)))
    bar = {"id": "mana_bar", "type": "bar", "piece": "kit/bar", "at": [4, 4]}
    title = {"id": "title", "type": "text", "text": "ab", "at": [4, 14]}
    spec = {"name": "hud", "elements": [{"id": "all", "type": "group", "children": [bar, title]}]}
    (home / "mod").mkdir()
    async with Client(server) as client:
        made = await client.call_tool("generate_texture", {"spec": PIECES})
        assert "gui_path" in made.content[0].text
        first = await client.call_tool("preview_screen", {"spec": spec})
        summary = json.loads(first.content[0].text)
        assert summary["issues"] == []
        assert Path(summary["screen_path"]).is_file()
        change = {"name": "hud", "overrides": {"mana_bar": {"value": 0.25}}}
        other = await client.call_tool("preview_screen", change)
        assert other.content[1].data != first.content[1].data
        wrong = await client.call_tool("preview_screen", {})
        assert wrong.is_error
        assert "needs 'spec', or the 'name'" in wrong.content[0].text
        done = await client.call_tool(
            "export_texture", {"name": "hud", "modid": "magi", "mod_path": str(home / "mod")}
        )
        assert json.loads(done.content[0].text)["created"] == ["assets/magi/gui_screens/hud.json"]
