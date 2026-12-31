"""MCP server behind the ``texgen-mcp`` command (stdio), for Claude Desktop and Claude Code.

Every tool calls ``TextureService`` only. Domain errors become tool errors whose message the model
reads; tools that make a texture also return the preview sheet as a PNG image.
"""

import argparse
import base64
import io
import json
import os
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Annotated, Any, Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult, ImageContent, TextContent
from PIL import Image, ImageOps
from pydantic import Field

from texture_gen.adapters.mcp.paths import ENV_ALLOWED_DIRS, PathPolicy
from texture_gen.application import TextureService
from texture_gen.domain.chat import ChatImage
from texture_gen.domain.export import ExportResult
from texture_gen.domain.model import ModelImport, ModelSpec
from texture_gen.domain.patch import PixelEdit
from texture_gen.domain.reference import ReferenceAnalysis
from texture_gen.domain.report import TextureResult
from texture_gen.domain.screen import Override, ScreenResult, ScreenSpec
from texture_gen.domain.sizes import MAX_SIZE
from texture_gen.domain.spec import MODID_PATTERN, ExportSpec, TextureSpec
from texture_gen.domain.sprite import MAX_SPRITE_SIDE, SpriteImport
from texture_gen.domain.target import GameTarget
from texture_gen.domain.types import TextureKind
from texture_gen.domain.vanilla import VanillaTextureInfo
from texture_gen.errors import TextureGenError

SERVER_NAME = "texture-gen"
CHAT_VIEW = 768
"""Largest side of the copy of a pasted image shown to the model."""

INSTRUCTIONS = """\
Makes Minecraft (Java) textures and 3D items that look like part of the game. You are the artist:
you write the drawing as rows of text, one character per pixel; the tool paints it exactly and
returns a preview you can see. Follow the user's words and images closely.

First:
- The user pasted an image: call get_chat_image at once (tools cannot see the conversation) and
  check that it is the same image.
- Before the first drawing of a conversation: get_drawing_guide (art rules, every kind of layer,
  complete examples), then 1 or 2 similar game textures with get_vanilla_texture, for style.

Pick by what the user has:
- A PIXEL ART image (square pixels): import_pixel_art, then a 'sprite' layer with it. Never redraw
  it by eye. Another image: analyze_reference, measure its proportions and draw.
- A NEW item or block: mode='compose', 'grid' layers and a legend of exact colors ('.' = no paint):
  {"name": "ruby", "kind": "item", "mode": "compose", "compose": {
   "legend": {"k": "#4a0f1c", "d": "#8a1c30", "b": "#b3283a", "l": "#e0586a", "w": "#ffc4c4"},
   "layers": [{"shape": {"type": "grid", "x": 4, "y": 4, "rows": ["..kkkk..", ".klwlbk.",
   "klwlbbdk", "kllbbbdk", "klbbbddk", "kbbbdddk", ".kbdddk.", "..kkkk.."]}}]}}
  Straight or slanted blades and rods: {"type": "band", "start": [5, 10], "end": [15, 0],
  "sections": ["klbdk"], "tip": 3}. Clubs, horns, bottles: 'taper'. A game item as the start:
  'sprite' named 'item/mace'. Faces that differ: compose.faces {"top": [...], "side": [...]}.
  Large areas: "materials", e.g. "pattern": "vanilla:block/cobblestone" borrows the light and dark
  of a game texture. Glass and ghosts: colors with alpha, '#8040c080'.
- A VARIANT of a game texture: mode='vanilla' keeps the drawing and changes colors. Ore: texture
  'block/diamond_ore', base 'block/stone', recolor [{"to": "#d01c3a"}]. Tool: 'item/diamond_sword',
  recolor [{"source": "<blade color>", "to": ...}]. Mob: kind='entity', 'entity/zombie/zombie';
  its egg: 'item/zombie_spawn_egg'. Names: list_vanilla_textures.
- A MOB: kind='entity' and compose.model: a game model (list_models) or new boxes {"parts": [...]};
  layers take "part" and "face". Never write a tail, wing or leg twice: 'parent' + 'at', 'repeat'
  (chains, rows, rings) and 'mirror_as'. Skin over all faces at once: 'coat'. Wings, fins, leaves:
  'web' on a box with a side of 0.
- A Blockbench model (.bbmodel), whole or one part: import_model.
- An item that is 3D in the hand: kind='item' with compose.model, plus its flat icon.
- Something that glows, flows or burns: a good still drawing first, then 'animation'.
- A block that is not a cube, or changes (lit, broken): kind='block' with compose.model, 'block'
  {"states": {"lit=true": {"layers": [...]}}}. Plants: 'block' {"shape": "cross"}, with 'stages'.
- Worn armor: kind='entity' on 'armor_outer' and 'armor_leggings', with 'armor'.
- Particles: kind='particle', 'frames' and how they move; a GIF plays the effect.
- Screens: kind='gui' for the pieces (panel, button, bar), then preview_screen to put them together.

Look at it better: "compare_with": "item/diamond_sword" puts the closest game texture beside it;
"in_hand": "handheld" (tools) or "generated" shows it in the player's hand.

Flow: draw -> generate_texture -> LOOK at the preview and compare it with what was asked -> correct
and generate again while something is wrong -> show the user. A few pixels: patch_texture. When the
user approves and wants it in the mod: export_texture (PNG, models, blockstate, names); tell them
its notes. If the game is not found, ask before calling download_minecraft (from Mojang, ~40 MB).

Style: 16x16 (32 when the features do not fit), light from the top left, 2 to 4 tones per material
with a hue shift, item edges light on the top left and dark on the bottom right (never one black
outline), clusters and not noise, blocks that tile.
"""

MAX_LISTED_TEXTURES = 300
"""Most texture names returned by list_vanilla_textures (the count says how many matched)."""


def _target_text(target: GameTarget) -> str:
    """What the instructions say about the user's Minecraft."""
    if target == GameTarget():
        return (
            "\nThe files are for the newest Minecraft installed. A mod for another one: set "
            '"target": {"version": "1.20.1", "loader": "forge"} in the spec.\n'
        )
    version = target.version or "the newest installed"
    loader = "" if target.loader is None else f" with {target.loader}"
    return (
        f"\nThe user's mods are for Minecraft {version}{loader}: game textures and files are "
        "already the ones of that version. Another one: 'target' in the spec.\n"
    )


@contextmanager
def _tool_errors() -> Iterator[None]:
    """Turn texture-gen errors into tool errors, whose message the model can act on."""
    try:
        yield
    except TextureGenError as exc:
        raise ToolError(str(exc)) from exc


def _summary(result: TextureResult) -> str:
    report = json.loads(result.report.to_json())
    metrics = {key: value for key, value in report["metrics"].items() if value is not None}
    summary: dict[str, Any] = {
        "passed": result.report.passed,
        "metrics": metrics,
        "issues": report["issues"],
        "texture_paths": [str(path) for path in result.texture_paths],
        "preview_path": str(result.preview_paths[0]),
    }
    if result.animation_path is not None:
        summary["animation_path"] = str(result.animation_path)
    if result.model_path is not None:
        summary["model_path"] = str(result.model_path)
    if result.gui_path is not None:
        summary["gui_path"] = str(result.gui_path)
    if result.block_model_paths:
        paths = result.block_model_paths.values()
        summary["block_model_paths"] = [str(path) for path in paths]
    if result.exported is not None:
        summary["exported"] = result.exported.model_dump(mode="json")
    if result.item_model_path is not None:
        summary["item_model_path"] = str(result.item_model_path)
    return json.dumps(summary, ensure_ascii=False)


def _with_preview(result: TextureResult) -> CallToolResult:
    image = base64.b64encode(result.preview_paths[0].read_bytes()).decode("ascii")
    return CallToolResult(
        content=[
            TextContent(type="text", text=_summary(result)),
            ImageContent(type="image", data=image, mime_type="image/png"),
        ]
    )


def _vanilla_result(info: VanillaTextureInfo) -> CallToolResult:
    summary = info.model_dump(mode="json", exclude={"preview_path"})
    summary["colors"] = [{"color": c["color"], "pixels": c["pixels"]} for c in summary["colors"]]
    if info.drawing is None:
        del summary["drawing"]
    image = base64.b64encode(info.preview_path.read_bytes()).decode("ascii")
    return CallToolResult(
        content=[
            TextContent(type="text", text=json.dumps(summary, ensure_ascii=False)),
            ImageContent(type="image", data=image, mime_type="image/png"),
        ]
    )


def _checked_spec(spec: TextureSpec, policy: PathPolicy) -> TextureSpec:
    if spec.reference is not None:
        path = policy.check(spec.reference.path)
        reference = spec.reference.model_copy(update={"path": path})
        spec = spec.model_copy(update={"reference": reference})
    compose = spec.compose
    if compose is not None and compose.reference is not None:
        guide = compose.reference.model_copy(update={"path": policy.check(compose.reference.path)})
        spec = spec.model_copy(update={"compose": compose.model_copy(update={"reference": guide})})
    if compose is not None and isinstance(compose.model, ModelSpec) and compose.model.source:
        policy.check(compose.model.source.path)
    if spec.export is not None:
        policy.check(spec.export.root)
    return spec


def _export_result(result: ExportResult, export: ExportSpec) -> CallToolResult:
    """The files by their path inside the mod: absolute ones would repeat its folder."""
    root = result.root or export.root

    def short(paths: tuple[Path, ...]) -> list[str]:
        return [str(p.relative_to(root)) if p.is_relative_to(root) else str(p) for p in paths]

    summary = {
        "mod": str(root),
        "dry_run": export.dry_run,
        "created": short(result.created),
        "updated": short(result.updated),
        "skipped": short(result.skipped),
        "unchanged": short(result.unchanged),
        "notes": result.notes,
    }
    text = json.dumps(summary, ensure_ascii=False)
    return CallToolResult(content=[TextContent(type="text", text=text)])


def _analysis_result(analysis: ReferenceAnalysis) -> CallToolResult:
    summary = analysis.model_dump(mode="json", exclude={"preview_path"})
    image = base64.b64encode(analysis.preview_path.read_bytes()).decode("ascii")
    return CallToolResult(
        content=[
            TextContent(type="text", text=json.dumps(summary, ensure_ascii=False)),
            ImageContent(type="image", data=image, mime_type="image/png"),
        ]
    )


def _import_result(result: SpriteImport) -> CallToolResult:
    sprites = [
        {"name": s.name, "width": s.width, "height": s.height, **s.model_dump(mode="json")}
        for s in result.sprites
    ]
    image = base64.b64encode(result.preview_path.read_bytes()).decode("ascii")
    return CallToolResult(
        content=[
            TextContent(type="text", text=json.dumps({"sprites": sprites}, ensure_ascii=False)),
            ImageContent(type="image", data=image, mime_type="image/png"),
        ]
    )


def _model_result(result: ModelImport) -> CallToolResult:
    """The parts in short: the rectangles of a large model would fill the conversation."""
    parts = [
        {
            "name": part.name,
            "from": result.bounds[part.name][0],
            "to": result.bounds[part.name][1],
            "boxes": len(part.cubes),
        }
        for part in result.model.parts
    ]
    summary = {
        "name": result.model.name,
        "texture": result.model.texture,
        "atlas": [result.model.width, result.model.height],
        "parts": parts,
        "animations": result.animations,
        "notes": result.notes,
        "preview_path": str(result.preview_path),
    }
    image = base64.b64encode(result.preview_path.read_bytes()).decode("ascii")
    return CallToolResult(
        content=[
            TextContent(type="text", text=json.dumps(summary, ensure_ascii=False)),
            ImageContent(type="image", data=image, mime_type="image/png"),
        ]
    )


def _chat_result(found: ChatImage, policy: PathPolicy) -> CallToolResult:
    if found.path is None:
        usable = tuple(image for image in found.recent if _is_allowed(image.path, policy))
        notes = found.notes
        if len(usable) < len(found.recent):
            notes = (*notes, f"some are outside the allowed folders ({ENV_ALLOWED_DIRS})")
        found = found.model_copy(update={"recent": usable, "notes": notes})
        text = found.model_dump_json(include={"recent", "notes"})
        return CallToolResult(content=[TextContent(type="text", text=text)])
    path = policy.check(found.path)
    with Image.open(path) as opened:
        view = ImageOps.exif_transpose(opened).convert("RGBA")
    view.thumbnail((CHAT_VIEW, CHAT_VIEW))
    buffer = io.BytesIO()
    view.save(buffer, format="PNG")
    image = base64.b64encode(buffer.getvalue()).decode("ascii")
    text = found.model_dump_json(include={"path", "width", "height"})
    return CallToolResult(
        content=[
            TextContent(type="text", text=text),
            ImageContent(type="image", data=image, mime_type="image/png"),
        ]
    )


def _is_allowed(path: Path, policy: PathPolicy) -> bool:
    try:
        policy.check(path)
    except TextureGenError:
        return False
    return True


def _add_image_tools(server: MCPServer, service: TextureService, policy: PathPolicy) -> None:
    """Tools that read the user's images."""

    @server.tool(structured_output=False)
    def get_chat_image() -> CallToolResult:
        """Get the image the user just pasted in the chat, as a file for the other tools.

        Call it right away when the user pastes an image: tools cannot see the conversation, but
        the image is still copied on the user's computer. Check that the one returned is the one in
        the conversation, then pass its 'path' to import_pixel_art, analyze_reference or
        compose.reference. If nothing is copied (e.g. the file was dragged in), 'recent' lists the
        images saved in the last day: pick by name and date, or ask the user. It never reads text.
        """
        with _tool_errors():
            return _chat_result(service.chat_image(), policy)

    @server.tool(structured_output=False)
    def analyze_reference(
        image_path: Annotated[str, Field(description="Reference image (PNG, JPG or WebP).")],
        colors: Annotated[
            int, Field(ge=2, le=16, description="Color groups to split the image into.")
        ] = 6,
        kind: Annotated[
            TextureKind,
            Field(description="'item'/'entity': cut out the subject; 'block': the whole image."),
        ] = TextureKind.ITEM,
    ) -> CallToolResult:
        """Split a reference image into numbered color groups, to follow it in a compose spec.

        Returns the groups (ref:0 is the largest) and a sheet with the image, the group map and
        the swatches. Use 'ref:N' as a material color and {"type": "region", "colors": [N]} as a
        shape, with compose.reference set to the same image and colors.
        """
        with _tool_errors():
            image = policy.check(Path(image_path))
            return _analysis_result(service.analyze_reference(image, colors, kind))

    @server.tool(structured_output=False)
    def import_pixel_art(
        image_path: Annotated[
            str, Field(description="Pixel art image (PNG, JPG or WebP), at any enlargement.")
        ],
        name: Annotated[str, Field(description="Sprite name in snake_case, e.g. 'ogre_club'.")],
        kind: Annotated[
            TextureKind,
            Field(description="'item'/'entity': cut out the drawings; 'block': the whole image."),
        ] = TextureKind.ITEM,
        colors: Annotated[
            int | None,
            Field(ge=2, le=64, description="Most colors per drawing. Null: as many as needed."),
        ] = None,
        pixels: Annotated[
            int | None,
            Field(
                ge=4,
                le=MAX_SPRITE_SIDE,
                description="Pixels on a drawing's longest side. Null: measured from the image.",
            ),
        ] = None,
    ) -> CallToolResult:
        """Read a pixel art image pixel by pixel, to edit the drawing instead of redrawing it.

        Use it whenever the user's image is already pixel art. Every drawing in the image is
        returned (rows, legend, size) and saved; use it by name in a compose layer:
        {"shape": {"type": "sprite", "name": "ogre_club", "straighten": true}}. The sheet shows
        the image next to what was read: if they differ, pass 'pixels'.
        """
        with _tool_errors():
            image = policy.check(Path(image_path))
            return _import_result(service.import_pixel_art(image, name, kind, colors, pixels))


def _add_model_tools(server: MCPServer, service: TextureService, policy: PathPolicy) -> None:
    """Tools about 3D models."""

    @server.tool(structured_output=False)
    def list_models(
        name: Annotated[
            str | None, Field(description="Only this model, e.g. an imported one. Null: all.")
        ] = None,
    ) -> CallToolResult:
        """Models to paint (compose.model): the game's and the ones opened with import_model.

        For each model: the texture it has, the atlas size and, per part and box,
        the rectangle [u, v, width, height] of every face. A layer with "part" (and "face")
        draws in that face's own coordinates, so the sizes here are the canvas of each face.
        """
        with _tool_errors():
            models = [info.model_dump(mode="json") for info in service.models(name)]
            return CallToolResult(
                content=[TextContent(type="text", text=json.dumps(models, ensure_ascii=False))]
            )

    @server.tool(structured_output=False)
    def import_model(
        model_path: Annotated[str, Field(description="A .bbmodel file (Blockbench project).")],
        name: Annotated[str, Field(description="Name for it in snake_case, e.g. 'forest_troll'.")],
        parts: Annotated[
            list[str] | None,
            Field(description="Only these parts, e.g. ['club']. Null: the whole model."),
        ] = None,
        texture: Annotated[
            str | None, Field(description="Which texture, when the project has several.")
        ] = None,
    ) -> CallToolResult:
        """Open a ready-made Blockbench model to repaint it, change it or reuse a part.

        Returns its parts (with their corners in the model's space) and a preview. Then use it by
        name: compose.model = "<name>", with {"shape": {"type": "sprite", "name": "<name>"}} as the
        first layer to start from its texture. The resulting .bbmodel keeps the groups and
        animations of the original. With 'parts', the atlas holds only their texture.
        """
        with _tool_errors():
            path = policy.check(Path(model_path))
            return _model_result(service.import_model(path, name, tuple(parts or ()), texture))


def _add_export_tool(server: MCPServer, service: TextureService, policy: PathPolicy) -> None:
    @server.tool(structured_output=False)
    def export_texture(  # noqa: PLR0913, PLR0917
        name: Annotated[str, Field(description="A generated texture or screen, by its 'name'.")],
        modid: Annotated[
            str, Field(pattern=MODID_PATTERN, description="The mod's id, e.g. 'ogremod'.")
        ],
        mod_path: Annotated[
            str, Field(description="The mod's folder, or its src/main/resources folder.")
        ],
        display_name: Annotated[
            str | None,
            Field(min_length=1, description="Name in the game. Null: from 'name' ('Cyan Ore')."),
        ] = None,
        overwrite: Annotated[
            bool, Field(description="Replace files that are there and different.")
        ] = False,
        dry_run: Annotated[bool, Field(description="Only say what would be written.")] = False,
        block_state: Annotated[
            Literal["auto", "simple", "axis", "facing"],
            Field(description="'axis' for logs and pillars; 'auto' turns blocks with a front."),
        ] = "auto",
        item_definitions: Annotated[
            bool | None,
            Field(description="items/<name>.json. Null: by the Minecraft version of the mod."),
        ] = None,
    ) -> CallToolResult:
        """Put a finished texture in the user's mod: PNG, models, blockstate and name.

        Use it when the user approves a texture and wants it in the mod; ask for the mod id and
        folder if you do not know them. Files of the user are never replaced unless 'overwrite'.
        A 3D item (compose.model) with an icon: export both, the flat one and the 3D one. Tell the
        user the 'notes': what is left to do in the code.
        """
        with _tool_errors():
            export = ExportSpec(
                modid=modid,
                root=policy.check(Path(mod_path)),
                overwrite=overwrite,
                dry_run=dry_run,
                display_name=display_name,
                block_state=block_state,
                item_definitions=item_definitions,
            )
            return _export_result(service.export_texture(name, export), export)


def _screen_result(result: ScreenResult) -> CallToolResult:
    image = base64.b64encode(result.preview_path.read_bytes()).decode("ascii")
    text = json.dumps(result.model_dump(mode="json"), ensure_ascii=False)
    return CallToolResult(
        content=[
            TextContent(type="text", text=text),
            ImageContent(type="image", data=image, mime_type="image/png"),
        ]
    )


def _add_screen_tool(server: MCPServer, service: TextureService) -> None:
    @server.tool(structured_output=False)
    def preview_screen(
        spec: Annotated[
            ScreenSpec | None, Field(description="The screen. Null: one made before, by 'name'.")
        ] = None,
        name: Annotated[
            str | None, Field(description="A screen made before, to see it again with overrides.")
        ] = None,
        overrides: Annotated[
            dict[str, Override] | None,
            Field(
                description=(
                    "Another moment of the screen, by element id: {'node_fire': {'state': "
                    "'bought'}, 'mana_bar': {'value': 0.3}}. It changes only this preview."
                )
            ),
        ] = None,
    ) -> CallToolResult:
        """See a whole screen of the mod: a skill tree, a bar over the game, a book, a chest.

        First make its pieces (kind='gui') and icons with generate_texture. Then say where each
        element is; texts use the game's own font. LOOK at the image and at the 'issues', correct
        and call again. export_texture with the screen's name puts the places in the mod.
        """
        with _tool_errors():
            chosen = spec if spec is not None else name
            if chosen is None:
                msg = "preview_screen needs 'spec', or the 'name' of a screen made before"
                raise ToolError(msg)
            return _screen_result(service.preview_screen(chosen, overrides))


def build_server(
    service: TextureService | None = None, policy: PathPolicy | None = None
) -> MCPServer:
    """Create the MCP server with its tools.

    Args:
        service: The facade to call; by default one writing to ``policy.workdir``.
        policy: Allowed paths; by default read from ``TEXGEN_WORKDIR``/``TEXGEN_ALLOWED_DIRS``.

    Returns:
        The server, ready to ``run()``.
    """
    policy = policy or PathPolicy.from_env(os.environ)
    service = service or TextureService(policy.workdir)
    server = MCPServer(SERVER_NAME, instructions=INSTRUCTIONS + _target_text(service.target))
    _add_image_tools(server, service, policy)
    _add_model_tools(server, service, policy)
    _add_export_tool(server, service, policy)
    _add_screen_tool(server, service)

    @server.tool()
    def get_spec_schema() -> dict[str, Any]:
        """JSON Schema of TextureSpec, with a description of every field."""
        return service.schema()

    @server.tool()
    def get_drawing_guide() -> str:
        """How to draw a good texture: art rules, how to write a grid, and complete examples.

        Read it before the first drawing (mode='compose') of a conversation.
        """
        return service.drawing_guide()

    @server.tool()
    def list_palettes() -> dict[str, Any]:
        """Palette presets (palette.preset) with their color ramps, dark to light."""
        return {"palettes": [info.model_dump(mode="json") for info in service.palettes()]}

    @server.tool(structured_output=False)
    def generate_texture(spec: TextureSpec) -> CallToolResult:
        """Make a texture from a TextureSpec. Returns the report summary and the preview sheet."""
        with _tool_errors():
            return _with_preview(service.generate(_checked_spec(spec, policy)))

    @server.tool(structured_output=False)
    def convert_image(
        image_path: Annotated[str, Field(description="Reference image (PNG, JPG or WebP).")],
        kind: Annotated[
            TextureKind,
            Field(description="'item' or 'block' (entities: use mode='vanilla' instead)."),
        ],
        name: Annotated[str, Field(description="Texture name in snake_case, e.g. 'ember_sword'.")],
        size: Annotated[
            int,
            Field(ge=1, le=MAX_SIZE, description="Side in pixels: 16 or 32 in the game."),
        ] = 16,
        max_colors: Annotated[
            int, Field(ge=2, le=64, description="Colors extracted from the image.")
        ] = 6,
    ) -> CallToolResult:
        """Convert a reference image into a texture with the default rules (a shortcut)."""
        with _tool_errors():
            image = policy.check(Path(image_path))
            return _with_preview(service.convert(image, kind, name, size, max_colors))

    @server.tool(structured_output=False)
    def patch_texture(
        texture_path: Annotated[str, Field(description="A texture PNG made by this server.")],
        edits: Annotated[list[PixelEdit], Field(description="Pixel edits, applied in order.")],
    ) -> CallToolResult:
        """Edit single pixels of a texture, then refresh its report and preview.

        The edits are saved in the texture's spec ('edits'), so generating it again keeps them.
        """
        with _tool_errors():
            return _with_preview(service.patch(policy.check(Path(texture_path)), edits))

    @server.tool()
    def validate_texture(
        texture_path: Annotated[str, Field(description="The PNG to check.")],
        kind: Annotated[TextureKind, Field(description="'item', 'block' or 'entity'.")],
    ) -> dict[str, Any]:
        """Measure a texture PNG and list its issues (nothing is written)."""
        with _tool_errors():
            report = service.validate(policy.check(Path(texture_path)), kind)
        data: dict[str, Any] = json.loads(report.to_json())
        return data

    @server.tool()
    def list_vanilla_textures(
        contains: Annotated[
            str, Field(description="Part of the name, e.g. 'ore' or 'sword'. Empty: all.")
        ] = "",
        kind: Annotated[
            Literal["block", "item", "entity", "particle", "gui"] | None,
            Field(description="Only one kind; entity: mobs and worn armor; gui: interface."),
        ] = None,
        version: Annotated[
            str | None, Field(description="Minecraft version; null: newest installed release.")
        ] = None,
    ) -> dict[str, Any]:
        """Search the vanilla textures of the user's Minecraft (names like 'block/diamond_ore')."""
        with _tool_errors():
            listing = service.vanilla_textures(contains, kind, version)
        return {
            "version": listing.version,
            "count": len(listing.textures),
            "textures": list(listing.textures[:MAX_LISTED_TEXTURES]),
        }

    @server.tool(structured_output=False)
    def get_vanilla_texture(
        texture: Annotated[str, Field(description="Texture name, e.g. 'item/diamond_sword'.")],
        version: Annotated[
            str | None, Field(description="Minecraft version; null: newest installed release.")
        ] = None,
    ) -> CallToolResult:
        """Show a vanilla texture: its colors (most used first), a preview and its pixels as text.

        'drawing' has the rows and legend of blocks and items. A 'sprite' layer named after the
        texture starts from that drawing.
        """
        with _tool_errors():
            return _vanilla_result(service.vanilla_texture(texture, version))

    @server.tool()
    def download_minecraft(
        version: Annotated[
            str | None, Field(description="Minecraft version; null: latest release.")
        ] = None,
    ) -> dict[str, Any]:
        """Download the official Minecraft client (.jar, about 40 MB) from Mojang to a local cache.

        Only needed when the user's game has no client jar for that version. Ask the user before
        calling it. Nothing is downloaded if the version is already on disk.
        """
        with _tool_errors():
            result = service.download_minecraft(version)
        data: dict[str, Any] = result.model_dump(mode="json")
        return data

    return server


def main(argv: Sequence[str] | None = None) -> None:
    """Run the ``texgen-mcp`` server over stdio (console-script entry point).

    Args:
        argv: Command-line arguments; defaults to ``sys.argv[1:]``.
    """
    parser = argparse.ArgumentParser(
        prog="texgen-mcp",
        description=(
            "texture-gen MCP server (stdio), for Claude Desktop or Claude Code. "
            "Environment: TEXGEN_WORKDIR (output folder, default ~/texture-gen-out) and "
            "TEXGEN_ALLOWED_DIRS (readable folders, separated by ':' or ';' on Windows), "
            "TEXGEN_MINECRAFT_DIR (the game folder), TEXGEN_CACHE_DIR (downloaded clients), "
            "TEXGEN_MINECRAFT_VERSION (e.g. 1.20.1) and TEXGEN_MOD_LOADER (forge, neoforge or "
            "fabric): what the user's mods are for."
        ),
    )
    parser.parse_args(argv)
    build_server().run()
