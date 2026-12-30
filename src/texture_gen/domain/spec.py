"""``TextureSpec``: the contract between Claude and the tool (PLAN §3.4).

Cross-field rules are field validators on the dependent field, so errors point at it
(e.g. ``loc=('reference',)``). Fields are validated in declaration order, so ``kind`` and
``mode`` are already in ``info.data`` when ``reference``, ``vanilla`` and ``compose`` are checked.
"""

from pathlib import Path
from typing import Any, Literal, Self

from pydantic import (
    Field,
    ValidationError,
    ValidationInfo,
    field_validator,
    model_validator,
)

from texture_gen.domain.animation import Animation, frame_compose
from texture_gen.domain.armor import ARMOR_MODELS, ArmorSpec
from texture_gen.domain.base import DomainModel
from texture_gen.domain.block import BlockSpec
from texture_gen.domain.color import SNAKE_CASE, Color, PaletteSpec
from texture_gen.domain.compose import ONE_DRAWING, ComposeSpec
from texture_gen.domain.gui import GuiSpec
from texture_gen.domain.hand import HandPose, HeldModel, HeldParent
from texture_gen.domain.particle import PARTICLE_SIZE, ParticleSpec
from texture_gen.domain.patch import PixelEdit
from texture_gen.domain.sizes import MAX_SIZE
from texture_gen.domain.sketch import main_sketch, sketches
from texture_gen.domain.target import GameRules, GameTarget, Loader, rules_for
from texture_gen.domain.types import Face, LightDirection, Mode, TextureKind
from texture_gen.domain.vanilla import VanillaSpec, is_entity_texture

MODID_PATTERN = r"^[a-z0-9_.-]+$"
COMPARE_PATTERN = r"^(block|item|particle|gui)/[a-z0-9_]+(/[a-z0-9_]+)*$"
_REMOVED_MODE = "describe"
_REMOVED_FIELDS = ("faces", "shape")


def _first_message(exc: ValueError) -> str:
    """The message of a nested validation, without the wrapping of Pydantic."""
    if isinstance(exc, ValidationError):
        return str(exc.errors()[0]["msg"]).removeprefix("Value error, ")
    return str(exc)


def _is_3d(info: ValidationInfo) -> bool:
    """Whether the spec being checked paints a model."""
    compose = info.data.get("compose")
    return compose is not None and compose.model is not None


def _check_entity_prefix(field: str, texture: str, kind: TextureKind) -> None:
    """Entity textures (``entity/...``) go with ``kind='entity'`` and only with it (SPEC-017).

    Raises:
        ValueError: The prefix and the kind do not match, with what to use instead.
    """
    is_entity = is_entity_texture(texture)
    if is_entity and kind is not TextureKind.ENTITY:
        msg = f"'{field}' {texture!r} is an entity texture: set kind='entity'"
        raise ValueError(msg)
    if not is_entity and kind is TextureKind.ENTITY:
        msg = (
            f"kind='entity' needs an 'entity/...' texture in '{field}', e.g. "
            f"'entity/zombie/zombie' (got {texture!r})"
        )
        raise ValueError(msg)


class ReferenceSpec(DomainModel):
    """Reference image to convert into a texture (mode='reference')."""

    path: Path = Field(description="Path to the reference image (PNG, JPG or WebP).")
    background: Literal["auto", "none", "alpha", "border_flood", "rembg"] = Field(
        default="auto",
        description=(
            "Background removal. 'auto': use the image alpha if present, else flood-fill from "
            "the border color (best with a plain background). 'rembg' needs the 'bg' extra."
        ),
    )
    crop: Literal["auto", "none", "center"] = Field(
        default="auto",
        description=(
            "Cropping. 'auto': items crop to the subject, blocks keep the whole image. "
            "'center': crop a centered square."
        ),
    )
    padding: float = Field(
        default=0.0,
        ge=0.0,
        le=0.5,
        description="Margin around the cropped subject, as a fraction of its size.",
    )


class DownscaleSpec(DomainModel):
    """How the reference image is reduced to the texture size."""

    method: str = Field(
        default="auto",
        pattern=SNAKE_CASE,
        description=(
            "Downscaler: 'nearest', 'box', 'mode' or 'edge_aware'. 'auto' picks 'edge_aware' "
            "for items and 'box' for blocks."
        ),
    )
    preserve_edges: bool = Field(
        default=True, description="Keep thin lines and the silhouette when reducing."
    )


class PostSpec(DomainModel):
    """Post-processing that gives the texture the Minecraft look."""

    tiling: Literal["auto", "none", "seamless"] = Field(
        default="auto",
        description=(
            "Make the texture tile without seams. 'auto': seamless for blocks only, and off when "
            "the texture is drawn with 'grid' or 'band' layers (it stays as written)."
        ),
    )
    light_direction: LightDirection = Field(
        default=LightDirection.TOP_LEFT, description="Light direction for shading."
    )
    max_colors: int | None = Field(
        default=None,
        ge=2,
        le=64,
        description="Maximum distinct colors in the final texture. Null: no extra limit.",
    )
    outline: Literal["auto", "none", "darken_base", "single"] = Field(
        default="auto",
        description=(
            "Item outline. 'darken_base': darkest shade of the inner neighbor; 'single': "
            "'outline_color'. 'auto': 'darken_base' for items; 'none' for blocks and for "
            "textures drawn with 'grid' or 'band' layers."
        ),
    )
    outline_color: Color | None = Field(
        default=None,
        validate_default=True,
        description="Outline color, required when outline='single'. Avoid pure black.",
    )
    remove_orphans: bool | Literal["auto"] = Field(
        default="auto",
        description=(
            "Recolor isolated pixels to match their neighbors. 'auto': on, except for textures "
            "drawn with 'grid' or 'band' layers."
        ),
    )
    clamp: bool = Field(
        default=True, description="Snap every pixel to the palette as the last step."
    )

    @field_validator("outline_color")
    @classmethod
    def _outline_color_matches_outline(
        cls, value: Color | None, info: ValidationInfo
    ) -> Color | None:
        outline = info.data.get("outline")
        if outline == "single" and value is None:
            msg = "outline='single' needs 'outline_color', e.g. '#2a1a10'"
            raise ValueError(msg)
        if outline is not None and outline != "single" and value is not None:
            msg = f"'outline_color' is only used with outline='single' (got outline={outline!r})"
            raise ValueError(msg)
        return value


class ExportSpec(DomainModel):
    """Where to write the Minecraft assets (assets/<modid>/...)."""

    modid: str = Field(
        pattern=MODID_PATTERN,
        description="Mod id (Minecraft namespace): lowercase letters, digits, '_', '.', '-'.",
    )
    root: Path = Field(
        description=(
            "Resources folder of the mod, the one that contains (or will contain) 'assets/', e.g. "
            "'.../src/main/resources'. The project folder works too."
        )
    )
    overwrite: bool = Field(default=False, description="Replace existing texture/model files.")
    dry_run: bool = Field(default=False, description="Report what would be written, write nothing.")
    display_name: str | None = Field(
        default=None,
        min_length=1,
        description="Name shown in the game (en_us.json). Null: from 'name', e.g. 'Cyan Ore'.",
    )
    block_state: Literal["auto", "simple", "axis", "facing"] = Field(
        default="auto",
        description=(
            "How a block is placed. 'simple': always the same; 'axis': lies on its side like a "
            "log; 'facing': its front turns to the player. 'auto': 'facing' with a front face, "
            "else 'simple'. It must match the block's code."
        ),
    )
    item_definitions: bool | None = Field(
        default=None,
        description=(
            "Write items/<name>.json, which Minecraft needs from 1.21.4 on. Null: by the version "
            "in 'target'."
        ),
    )


class TextureSpec(DomainModel):
    """Specification of one Minecraft texture: what to make and how.

    Rules: mode='reference' needs 'reference'; mode='vanilla' needs 'vanilla'; mode='compose'
    needs 'compose'.
    """

    name: str = Field(
        pattern=SNAKE_CASE,
        min_length=1,
        description="Texture/asset name in snake_case, e.g. 'cyan_ore'.",
    )
    kind: TextureKind = Field(
        description=(
            "'item', 'block', 'particle', 'gui' (pieces of a screen) or 'entity' (a mob texture "
            "atlas: mode='vanilla' to recolor one, mode='compose' with compose.model to paint a "
            "new one). An item with compose.model is 3D in the hand; a block with one has its "
            "shape."
        )
    )
    size: int = Field(
        default=16,
        ge=1,
        le=MAX_SIZE,
        description=(
            "Texture size in pixels (square). Any size works, but prefer the game's own: 16 "
            "(almost every item and block) or 32 (more detail); 64 is rare; particles are 8 "
            "unless you say. Ignored for kind='entity' and models, which keep the size of the "
            "vanilla texture or model."
        ),
    )
    seed: int = Field(
        default=0,
        ge=0,
        description="Random seed (>= 0). The same spec and seed give the same texture.",
    )
    mode: Mode = Field(
        description=(
            "'compose': draw something new, pixel by pixel ('grid' layers) and with shapes and "
            "materials (best for anything that does not exist); 'vanilla': recolor a texture of "
            "the installed Minecraft (best for variants); 'reference': shrink an image."
        )
    )
    reference: ReferenceSpec | None = Field(
        default=None,
        validate_default=True,
        description="Reference image. Required when mode='reference', not allowed otherwise.",
    )
    vanilla: VanillaSpec | None = Field(
        default=None,
        validate_default=True,
        description=(
            "Vanilla texture to recolor. Required when mode='vanilla', not allowed otherwise."
        ),
    )
    compose: ComposeSpec | None = Field(
        default=None,
        validate_default=True,
        description="Layers and materials. Required when mode='compose', not allowed otherwise.",
    )
    block: BlockSpec | None = Field(
        default=None,
        description=(
            "Blocks with more than a main drawing: 'states' (lit, broken), 'placement', and "
            "plants ('shape', 'upper', 'stages', 'potted')."
        ),
    )
    particle: ParticleSpec | None = Field(
        default=None,
        description=(
            "kind='particle': its 'frames' (drawings), and its 'motion', which the preview plays "
            "and the mod gets as numbers."
        ),
    )
    gui: GuiSpec | None = Field(
        default=None,
        description=(
            "kind='gui' with mode='compose': the pieces of a screen (panel, button, bar, slot, "
            "icon), each with its size, states and borders. They share compose.legend; "
            "compose.layers stays empty."
        ),
    )
    armor: ArmorSpec | None = Field(
        default=None,
        description=(
            "Worn armor (kind='entity'): {'material': 'salamander', 'layer': 'outer'}, painted on "
            "the model 'armor_outer' (or 'leggings' on 'armor_leggings'). The preview shows it on "
            "a player. The icons of the inventory are four items apart."
        ),
    )
    downscale: DownscaleSpec = Field(
        default_factory=DownscaleSpec, description="Downscaling of the reference image."
    )
    palette: PaletteSpec = Field(default_factory=PaletteSpec, description="Allowed colors.")
    post: PostSpec = Field(default_factory=PostSpec, description="Post-processing.")
    animation: Animation | Literal["vanilla"] | None = Field(
        default=None,
        description=(
            "Items and blocks that move, like the game's lava, fire and sea lantern. 'vanilla' "
            "(with mode='vanilla'): keep every frame and the timing of the game's texture. An "
            "object: drawn 'frames' or calculated 'effects', e.g. {'effects': [{'type': 'pulse', "
            "'colors': ['g']}], 'count': 8, 'frametime': 3}. Null: a still texture."
        ),
    )
    compare_with: str | None = Field(
        default=None,
        pattern=COMPARE_PATTERN,
        description=(
            "Game texture to show next to the result in the preview, e.g. 'item/netherite_sword' "
            "or 'block/obsidian': judge the style, size and contrast against it. It does not "
            "change the texture. Items and blocks only; needs the user's Minecraft."
        ),
    )
    in_hand: HeldParent | HandPose | HeldModel | None = Field(
        default=None,
        description=(
            "Items only: also show the item in the player's hand in the preview (first person, "
            "and as other players see it). 'handheld' for tools, weapons and staffs, 'generated' "
            "for other items: the parent of the item's model in the mod. An object sets a custom "
            "pose (larger, shifted, leaning). It does not change the texture. For a 3D item (with "
            "compose.model): {'grip': [x, y, z], 'tip': 'up', 'icon': '<flat texture>'}."
        ),
    )
    edits: dict[Face, tuple[PixelEdit, ...]] = Field(
        default_factory=dict,
        description=(
            "Pixel edits per face ('all' for items, mobs and one-drawing blocks), applied after "
            "the post-processing, in order. patch_texture adds to them; leave them out of a new "
            "spec to drop the edits."
        ),
    )
    target: GameTarget | None = Field(
        default=None,
        description=(
            "Minecraft version and mod loader the files are for, e.g. {'version': '1.20.1', "
            "'loader': 'forge'}. Null: what is set in the tool."
        ),
    )
    export: ExportSpec | None = Field(
        default=None,
        description=(
            "Also write it in a mod's assets every time it is generated. Null (better while "
            "drawing): only the work dir; export it once it is approved."
        ),
    )

    @model_validator(mode="before")
    @classmethod
    def _without_generators(cls, data: Any) -> Any:
        """Explain the removed procedural mode; ignore its empty fields in older saved specs."""
        if not isinstance(data, dict):
            return data
        used = [name for name in _REMOVED_FIELDS if data.get(name)]
        if data.get("mode") == _REMOVED_MODE or used:
            what = "mode='describe'" if data.get("mode") == _REMOVED_MODE else f"'{used[0]}'"
            msg = (
                f"{what} was removed (SPEC-022): draw it with mode='compose' (a 'grid' layer; "
                "compose.faces when a block's faces differ), or recolor a game texture with "
                "mode='vanilla'"
            )
            raise ValueError(msg)
        data = {key: value for key, value in data.items() if key not in _REMOVED_FIELDS}
        if data.get("kind") == TextureKind.PARTICLE:
            return {"size": PARTICLE_SIZE} | data
        return data

    @field_validator("mode")
    @classmethod
    def _entity_modes(cls, value: Mode, info: ValidationInfo) -> Mode:
        entity_modes = (Mode.VANILLA, Mode.COMPOSE)
        kind = info.data.get("kind")
        if kind in (TextureKind.PARTICLE, TextureKind.GUI) and value is Mode.REFERENCE:
            msg = f"kind='{kind}' is drawn with mode='compose' (or recolored with mode='vanilla')"
            raise ValueError(msg)
        if info.data.get("kind") is TextureKind.ENTITY and value not in entity_modes:
            msg = (
                "entities use mode='vanilla' (recolor e.g. 'entity/zombie/zombie') or "
                "mode='compose' with compose.model (paint a new texture on a model, SPEC-020)"
            )
            raise ValueError(msg)
        return value

    @field_validator("reference")
    @classmethod
    def _reference_matches_mode(
        cls, value: ReferenceSpec | None, info: ValidationInfo
    ) -> ReferenceSpec | None:
        mode = info.data.get("mode")
        if mode is Mode.REFERENCE and value is None:
            msg = (
                "mode='reference' requires 'reference': set reference.path to the image, "
                "e.g. {'path': 'refs/sword.png'}"
            )
            raise ValueError(msg)
        if mode is not Mode.REFERENCE and value is not None:
            msg = "'reference' is only used with mode='reference'; remove it or change the mode"
            raise ValueError(msg)
        return value

    @field_validator("vanilla")
    @classmethod
    def _vanilla_matches_mode(
        cls, value: VanillaSpec | None, info: ValidationInfo
    ) -> VanillaSpec | None:
        mode = info.data.get("mode")
        if mode is Mode.VANILLA and value is None:
            msg = (
                "mode='vanilla' requires 'vanilla', e.g. {'texture': 'block/diamond_ore', "
                "'base': 'block/stone', 'recolor': [{'to': '#d01c3a'}]}"
            )
            raise ValueError(msg)
        if mode is not Mode.VANILLA and value is not None:
            msg = "'vanilla' is only used with mode='vanilla'; remove it or change the mode"
            raise ValueError(msg)
        kind = info.data.get("kind")
        if value is not None and kind is not None:
            _check_entity_prefix("texture", value.texture, kind)
            if value.base is not None:
                _check_entity_prefix("base", value.base, kind)
        return value

    @field_validator("animation")
    @classmethod
    def _animation_matches_mode(
        cls, value: Animation | str | None, info: ValidationInfo
    ) -> Animation | str | None:
        if value is None:
            return value
        if info.data.get("kind") is TextureKind.ENTITY:
            msg = (
                "'animation' is for items and blocks: the game does not animate mob textures "
                "(a mob moves with its model)"
            )
            raise ValueError(msg)
        if info.data.get("kind") is TextureKind.GUI:
            msg = "'animation' is for items and blocks: draw the moments of a piece as 'states'"
            raise ValueError(msg)
        if info.data.get("kind") is TextureKind.PARTICLE:
            msg = "the game does not animate particle images: use particle.frames and 'motion'"
            raise ValueError(msg)
        if _is_3d(info):
            msg = "'animation' is for flat items and cubes, not for a 3D item or block"
            raise ValueError(msg)
        mode = info.data.get("mode")
        if isinstance(value, str):
            if mode is not Mode.VANILLA:
                msg = (
                    "animation='vanilla' keeps the frames of a game texture: it needs "
                    "mode='vanilla'. Use an object with 'frames' or 'effects'"
                )
                raise ValueError(msg)
            return value
        if value.frames and mode is not Mode.COMPOSE:
            msg = "animation.frames are drawn over compose.layers: use mode='compose', or 'effects'"
            raise ValueError(msg)
        compose = info.data.get("compose")
        if compose is not None:
            for index, frame in enumerate(value.frames):
                try:
                    frame_compose(compose, frame)
                except ValueError as exc:
                    msg = f"frames[{index}]: {_first_message(exc)}"
                    raise ValueError(msg) from exc
        return value

    @field_validator("compare_with")
    @classmethod
    def _compare_is_not_for_entities(cls, value: str | None, info: ValidationInfo) -> str | None:
        if value is not None and info.data.get("kind") is TextureKind.ENTITY:
            msg = "'compare_with' is only for items and blocks: the 3D views show a mob"
            raise ValueError(msg)
        if value is not None and _is_3d(info):
            msg = "'compare_with' compares flat drawings, not models: use it on the item's icon"
            raise ValueError(msg)
        return value

    @field_validator("in_hand")
    @classmethod
    def _in_hand_is_for_items(
        cls, value: HeldParent | HandPose | HeldModel | None, info: ValidationInfo
    ) -> HeldParent | HandPose | HeldModel | None:
        if value is not None and info.data.get("kind") is not TextureKind.ITEM:
            msg = "'in_hand' is only for kind='item'; remove it"
            raise ValueError(msg)
        if isinstance(value, HeldModel) and "compose" in info.data and not _is_3d(info):
            msg = (
                "in_hand 'grip', 'tip' and 'icon' are for a 3D item: they need compose.model. A "
                "flat one takes 'handheld', 'generated' or a pose"
            )
            raise ValueError(msg)
        return value

    @field_validator("compose")
    @classmethod
    def _compose_matches_mode(
        cls, value: ComposeSpec | None, info: ValidationInfo
    ) -> ComposeSpec | None:
        mode = info.data.get("mode")
        if mode is Mode.COMPOSE and value is None:
            msg = (
                "mode='compose' requires 'compose', e.g. {'materials': {'stone': {'color': "
                "'#7a7a7a', 'pattern': 'vanilla:block/cobblestone'}}, 'layers': "
                "[{'material': 'stone'}]}"
            )
            raise ValueError(msg)
        if mode is not Mode.COMPOSE and value is not None:
            msg = "'compose' is only used with mode='compose'; remove it or change the mode"
            raise ValueError(msg)
        is_entity = info.data.get("kind") is TextureKind.ENTITY
        if value is not None and is_entity and value.model is None:
            msg = (
                "kind='entity' with mode='compose' needs compose.model, the model to paint: "
                "'iron_golem', 'zombie' or 'creeper' (see list_models)"
            )
            raise ValueError(msg)
        if value is not None and value.faces and info.data.get("kind") is not TextureKind.BLOCK:
            msg = "compose.faces is only for kind='block'; use compose.layers"
            raise ValueError(msg)
        flat = info.data.get("kind") in (TextureKind.PARTICLE, TextureKind.GUI)
        if value is not None and value.model and flat:
            msg = f"kind='{info.data['kind']}' is flat: remove compose.model"
            raise ValueError(msg)
        if value is not None and value.faces and value.model is not None:
            msg = "a block takes compose.faces (a cube) or compose.model (boxes), not both"
            raise ValueError(msg)
        return value

    @field_validator("block")
    @classmethod
    def _block_matches_kind(cls, value: BlockSpec | None, info: ValidationInfo) -> BlockSpec | None:
        if value is None:
            return value
        if info.data.get("kind") is not TextureKind.BLOCK:
            msg = "'block' is only for kind='block'; remove it"
            raise ValueError(msg)
        drawn = [name for name in ("states", "upper", "stages") if getattr(value, name)]
        if drawn and info.data.get("mode") is not Mode.COMPOSE:
            msg = f"block.{drawn[0]} are drawn with the legend of 'compose': use mode='compose'"
            raise ValueError(msg)
        compose = info.data.get("compose")
        if value.shape is not None and compose is not None and (compose.model or compose.faces):
            msg = "a plant (block.shape) is one flat drawing: use compose.layers, no model or faces"
            raise ValueError(msg)
        return value

    @field_validator("particle")
    @classmethod
    def _particle_matches_kind(
        cls, value: ParticleSpec | None, info: ValidationInfo
    ) -> ParticleSpec | None:
        if value is not None and info.data.get("kind") is not TextureKind.PARTICLE:
            msg = "'particle' is only for kind='particle'; remove it"
            raise ValueError(msg)
        if value is not None and value.frames and info.data.get("mode") is not Mode.COMPOSE:
            msg = "particle.frames are drawn with the legend of 'compose': use mode='compose'"
            raise ValueError(msg)
        return value

    @field_validator("gui")
    @classmethod
    def _gui_matches_kind(cls, value: GuiSpec | None, info: ValidationInfo) -> GuiSpec | None:
        if value is None:
            return value
        if info.data.get("kind") is not TextureKind.GUI:
            msg = "'gui' is only for kind='gui'; remove it"
            raise ValueError(msg)
        compose = info.data.get("compose")
        if "compose" in info.data and compose is None:
            msg = "gui.pieces are drawn with the legend of 'compose': use mode='compose'"
            raise ValueError(msg)
        if compose is not None and compose.layers:
            msg = "with gui.pieces, each piece has its own 'layers': leave compose.layers empty"
            raise ValueError(msg)
        return value

    @field_validator("armor")
    @classmethod
    def _armor_matches_model(
        cls, value: ArmorSpec | None, info: ValidationInfo
    ) -> ArmorSpec | None:
        if value is None:
            return value
        if info.data.get("kind") is not TextureKind.ENTITY:
            msg = "'armor' is worn armor: use kind='entity' (its icons are plain items)"
            raise ValueError(msg)
        compose, wanted = info.data.get("compose"), ARMOR_MODELS[value.layer]
        if compose is None:
            if value.layer == "full":
                msg = "armor.layer='full' is painted: use mode='compose', or 'outer' or 'leggings'"
                raise ValueError(msg)
            return value
        if value.layer == "full" and compose.model not in ARMOR_MODELS.values():
            return value
        if compose.model != wanted:
            msg = (
                f"armor.layer={value.layer!r} is painted on compose.model={wanted!r}. New 3D parts "
                "need layer='full'"
            )
            raise ValueError(msg)
        return value

    @model_validator(mode="after")
    def _armor_model_says_whose(self) -> Self:
        model = None if self.compose is None else self.compose.model
        if self.armor is None and model in ARMOR_MODELS.values():
            msg = (
                f"compose.model={model!r} is worn armor: add 'armor', e.g. {{'material': "
                "'salamander', 'layer': 'outer'}"
            )
            raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def _a_screen_has_pieces(self) -> Self:
        if self.kind is TextureKind.GUI and self.compose is not None and self.gui is None:
            msg = (
                "kind='gui' needs 'gui', e.g. {'pieces': [{'name': 'node', 'size': [26, 26], "
                "'layers': [...]}]}"
            )
            raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def _every_drawing_fits(self) -> Self:
        drawn = sketches(self)
        empty = self.compose is not None and not self.compose.named_layers()
        if empty and (not drawn or main_sketch(self) is None):
            raise ValueError(ONE_DRAWING)
        return self

    @property
    def is_plant(self) -> bool:
        """Whether it is a block made of crossed or lying blades."""
        return self.block is not None and self.block.shape is not None

    @property
    def rules(self) -> GameRules:
        """What the files look like in the Minecraft version of ``target``.

        Raises:
            SpecError: The version is too old.
        """
        return rules_for(None if self.target is None else self.target.version)

    @property
    def loader(self) -> Loader | None:
        """The mod loader, when it is known."""
        return None if self.target is None else self.target.loader

    @classmethod
    def json_schema(cls) -> dict[str, Any]:
        """Return the JSON Schema of the spec, with a description on every field.

        Returns:
            The schema as a JSON-serializable dict (served by ``texgen schema`` and the MCP).
        """
        return cls.model_json_schema()
