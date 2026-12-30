"""``TextureSpec``: the contract between Claude and the tool (PLAN §3.4).

Cross-field rules are field validators on the dependent field, so errors point at it
(e.g. ``loc=('reference',)``). Fields are validated in declaration order, so ``kind`` and
``mode`` are already in ``info.data`` when ``reference``, ``faces`` and ``shape`` are checked.
"""

from pathlib import Path
from typing import Any, Literal, Self

from pydantic import Field, ValidationInfo, field_validator, model_validator

from texture_gen.domain.base import DomainModel
from texture_gen.domain.color import SNAKE_CASE, Color, PaletteSpec
from texture_gen.domain.compose import ComposeSpec
from texture_gen.domain.patch import PixelEdit
from texture_gen.domain.types import Face, LightDirection, Mode, TextureKind
from texture_gen.domain.vanilla import ENTITY_PREFIX, VanillaSpec

MODID_PATTERN = r"^[a-z0-9_.-]+$"
_FACE_COVERAGE = frozenset({Face.TOP, Face.SIDE})


def _check_entity_prefix(field: str, texture: str, kind: TextureKind) -> None:
    """Entity textures (``entity/...``) go with ``kind='entity'`` and only with it (SPEC-017).

    Raises:
        ValueError: The prefix and the kind do not match, with what to use instead.
    """
    is_entity = texture.startswith(ENTITY_PREFIX)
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


class FaceSpec(DomainModel):
    """Procedural generator for one block face."""

    generator: str = Field(
        pattern=SNAKE_CASE,
        description="Generator name, e.g. 'stone' or 'ore'. List them with the generators tool.",
    )
    params: dict[str, Any] = Field(
        default_factory=dict,
        description="Generator parameters. Omitted ones use the generator defaults.",
    )


class ShapeSpec(DomainModel):
    """Item shape (mode='describe'): a template with parameters, or free layers."""

    template: str | None = Field(
        default=None,
        pattern=SNAKE_CASE,
        description="Shape template, e.g. 'sword', 'pickaxe', 'ingot', 'gem'.",
    )
    params: dict[str, Any] = Field(
        default_factory=dict,
        description="Template parameters and overrides, e.g. materials. Only with 'template'.",
    )
    layers: tuple[dict[str, Any], ...] = Field(
        default=(),
        description="Free layers (primitive, material, shading, z), used instead of 'template'.",
    )

    @model_validator(mode="after")
    def _template_xor_layers(self) -> Self:
        if (self.template is None) == (not self.layers):
            msg = "set exactly one of 'template' (e.g. 'sword') or 'layers'"
            raise ValueError(msg)
        if self.params and self.template is None:
            msg = "'params' only applies to 'template'; put the values in each layer instead"
            raise ValueError(msg)
        return self


class PostSpec(DomainModel):
    """Post-processing that gives the texture the Minecraft look."""

    tiling: Literal["auto", "none", "seamless"] = Field(
        default="auto",
        description=(
            "Make the texture tile without seams. 'auto': seamless for blocks only, and off when "
            "the texture is drawn with a 'grid' layer (it stays as written)."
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
            "textures drawn with a 'grid' layer."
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
            "drawn with a 'grid' layer."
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
    root: Path = Field(description="Resources folder that contains (or will contain) 'assets/'.")
    overwrite: bool = Field(default=False, description="Replace existing texture/model files.")
    dry_run: bool = Field(default=False, description="Report what would be written, write nothing.")


class TextureSpec(DomainModel):
    """Specification of one Minecraft texture: what to make and how.

    Rules: mode='reference' needs 'reference'; mode='vanilla' needs 'vanilla'; mode='compose'
    needs 'compose'. mode='describe' needs 'faces' for blocks and 'shape' for items.
    """

    name: str = Field(
        pattern=SNAKE_CASE,
        min_length=1,
        description="Texture/asset name in snake_case, e.g. 'cyan_ore'.",
    )
    kind: TextureKind = Field(
        description=(
            "'item', 'block' or 'entity' (a mob texture atlas: mode='vanilla' to recolor one, "
            "mode='compose' with compose.model to paint a new one)."
        )
    )
    size: Literal[16, 32, 64] = Field(
        default=16,
        description=(
            "Texture size in pixels (square). 16 is the vanilla size. Ignored for kind='entity', "
            "which keeps the size of the vanilla texture or model (e.g. 64x32)."
        ),
    )
    seed: int = Field(
        default=0,
        ge=0,
        description="Random seed (>= 0). The same spec and seed give the same texture.",
    )
    mode: Mode = Field(
        description=(
            "'compose': draw something new from layers of shapes and materials (best for new "
            "blocks and items); 'vanilla': recolor a texture of the installed Minecraft (best for "
            "variants); 'describe': procedural generation; 'reference': convert an image."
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
    downscale: DownscaleSpec = Field(
        default_factory=DownscaleSpec, description="Downscaling of the reference image."
    )
    palette: PaletteSpec = Field(default_factory=PaletteSpec, description="Allowed colors.")
    faces: dict[Face, FaceSpec] = Field(
        default_factory=dict,
        validate_default=True,
        description=(
            "Generator per block face (kind='block', mode='describe'). Needs 'all', or both "
            "'top' and 'side'. A specific face overrides 'all'; 'bottom' falls back to 'top', "
            "'front'/'back' to 'side'."
        ),
    )
    shape: ShapeSpec | None = Field(
        default=None,
        validate_default=True,
        description="Item shape. Required when kind='item' and mode='describe'.",
    )
    post: PostSpec = Field(default_factory=PostSpec, description="Post-processing.")
    edits: dict[Face, tuple[PixelEdit, ...]] = Field(
        default_factory=dict,
        description=(
            "Pixel edits per face ('all' for items, mobs and one-drawing blocks), applied after "
            "the post-processing, in order. patch_texture adds to them; leave them out of a new "
            "spec to drop the edits."
        ),
    )
    export: ExportSpec | None = Field(
        default=None, description="Export to a mod's assets. Null: only write to the work dir."
    )

    @field_validator("mode")
    @classmethod
    def _entity_modes(cls, value: Mode, info: ValidationInfo) -> Mode:
        entity_modes = (Mode.VANILLA, Mode.COMPOSE)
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
        if value is not None and not is_entity and value.model is not None:
            msg = "compose.model is only used with kind='entity'; remove it or change the kind"
            raise ValueError(msg)
        if value is not None and value.faces and info.data.get("kind") is not TextureKind.BLOCK:
            msg = "compose.faces is only for kind='block'; use compose.layers"
            raise ValueError(msg)
        return value

    @field_validator("faces")
    @classmethod
    def _faces_match_kind(
        cls, value: dict[Face, FaceSpec], info: ValidationInfo
    ) -> dict[Face, FaceSpec]:
        kind, mode = info.data.get("kind"), info.data.get("mode")
        if value and kind is TextureKind.ITEM:
            msg = "'faces' is only for kind='block'; describe items with 'shape'"
            raise ValueError(msg)
        if value and mode is not Mode.DESCRIBE:
            msg = "'faces' is only used with mode='describe'; remove it or change the mode"
            raise ValueError(msg)
        if kind is TextureKind.BLOCK and mode is Mode.DESCRIBE:
            if not value:
                msg = (
                    "kind='block' with mode='describe' requires 'faces', "
                    "e.g. {'all': {'generator': 'stone'}}"
                )
                raise ValueError(msg)
            missing = _FACE_COVERAGE - value.keys()
            if Face.ALL not in value and missing:
                names = ", ".join(sorted(f"'{face}'" for face in missing))
                msg = f"'faces' needs 'all', or both 'top' and 'side' (missing {names})"
                raise ValueError(msg)
        return value

    @field_validator("shape")
    @classmethod
    def _shape_matches_kind(cls, value: ShapeSpec | None, info: ValidationInfo) -> ShapeSpec | None:
        kind, mode = info.data.get("kind"), info.data.get("mode")
        if value is not None and kind is TextureKind.BLOCK:
            msg = "'shape' is only for kind='item'; describe blocks with 'faces'"
            raise ValueError(msg)
        if value is not None and mode is not Mode.DESCRIBE:
            msg = "'shape' is only used with mode='describe'; remove it or change the mode"
            raise ValueError(msg)
        if value is None and kind is TextureKind.ITEM and mode is Mode.DESCRIBE:
            msg = "kind='item' with mode='describe' requires 'shape', e.g. {'template': 'sword'}"
            raise ValueError(msg)
        return value

    @classmethod
    def json_schema(cls) -> dict[str, Any]:
        """Return the JSON Schema of the spec, with a description on every field.

        Returns:
            The schema as a JSON-serializable dict (served by ``texgen schema`` and the MCP).
        """
        return cls.model_json_schema()
