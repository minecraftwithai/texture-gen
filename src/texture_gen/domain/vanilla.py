"""Vanilla base (SPEC-016): recolor a texture of the user's own Minecraft install.

The textures belong to Mojang: they are read from the user's game, never shipped with the tool.
"""

from pathlib import Path
from typing import Literal

from pydantic import Field

from texture_gen.domain.armor import ARMOR_PREFIX
from texture_gen.domain.base import Area, DomainModel
from texture_gen.domain.color import Color
from texture_gen.domain.sprite import Sprite

TEXTURE_PATTERN = r"^(block|item|entity|particle|gui|models/armor)/[a-z0-9_]+(/[a-z0-9_]+)*$"
"""Vanilla texture name: ``block/<name>``, ``item/<name>``, ``entity/<path>``, ``particle/<name>``,
``gui/<path>`` or ``models/armor/<name>`` (inside textures/, no .png)."""
VERSION_PATTERN = r"^[0-9A-Za-z][0-9A-Za-z_.+-]*$"
ENTITY_PREFIX = "entity/"
"""Prefix of entity textures; they go with ``kind='entity'`` (SPEC-017)."""


def is_entity_texture(name: str) -> bool:
    """Whether a game texture goes around a body: a mob's, or worn armor (SPEC-039)."""
    return name.startswith((ENTITY_PREFIX, ARMOR_PREFIX))


class RecolorSpec(DomainModel):
    """One recolor rule: which colors of the vanilla texture change, and to what."""

    source: Literal["auto"] | Color = Field(
        default="auto",
        description=(
            "Colors to change. 'auto': with 'base', every pixel that differs from the base "
            "(e.g. the ore); without it, the dominant color group. A hex color: the colors of "
            "that hue (e.g. the diamond blade of a sword, not its handle)."
        ),
    )
    to: Color = Field(
        description=(
            "Target color: the average tone of the selected colors becomes this one; their "
            "shading (lighter, darker, hue shift) is kept."
        )
    )
    area: Area | None = Field(
        default=None,
        description=(
            "Only pixels inside this rectangle [x, y, width, height] (texture pixels, read from "
            "the preview grid), e.g. [16, 16, 24, 16] for a mob's shirt. Null: the whole texture."
        ),
    )


class VanillaSpec(DomainModel):
    """The vanilla texture to start from and how to recolor it."""

    texture: str = Field(
        pattern=TEXTURE_PATTERN,
        description=(
            "Vanilla texture, e.g. 'block/diamond_ore', 'item/diamond_sword' or "
            "'entity/zombie/zombie' (entities need kind='entity'). Worn armor: "
            "'models/armor/iron_layer_1', or 'entity/equipment/humanoid/iron' from 1.21.2 on."
        ),
    )
    version: str | None = Field(
        default=None,
        pattern=VERSION_PATTERN,
        description="Minecraft version to read it from. Null: the newest installed release.",
    )
    base: str | None = Field(
        default=None,
        pattern=TEXTURE_PATTERN,
        description=(
            "Texture the vanilla one is drawn over, e.g. 'block/stone' for stone ores or "
            "'block/deepslate' for deepslate ores: only the pixels that differ are recolored."
        ),
    )
    recolor: tuple[RecolorSpec, ...] = Field(
        min_length=1, description="Recolor rules, applied in order; a pixel changes once at most."
    )


class ColorCount(DomainModel):
    """A color of a texture and how many pixels use it."""

    color: Color = Field(description="The color.")
    pixels: int = Field(ge=1, description="Visible pixels (alpha > 0) with this color.")


class VanillaTextureInfo(DomainModel):
    """A vanilla texture as shown to Claude: its colors and a preview sheet."""

    texture: str = Field(description="Texture name, e.g. 'block/diamond_ore'.")
    version: str = Field(description="Minecraft version it was read from.")
    size: int = Field(ge=1, description="Side in pixels (first frame for animations).")
    frames: int = Field(
        default=1,
        ge=1,
        description="Frames when the game animates it (animation='vanilla' recolors them all).",
    )
    colors: tuple[ColorCount, ...] = Field(description="Opaque colors, most used first.")
    drawing: Sprite | None = Field(
        default=None, description="Its pixels as text (blocks and items up to 32 pixels)."
    )
    preview_path: Path = Field(description="Preview sheet of the texture.")


class VanillaTextureList(DomainModel):
    """Vanilla texture names of one Minecraft version."""

    version: str = Field(description="Minecraft version.")
    textures: tuple[str, ...] = Field(description="Matching texture names, sorted.")


class VanillaDownload(DomainModel):
    """The official client jar, available locally."""

    version: str = Field(description="Minecraft version.")
    path: Path = Field(description="Where the client jar is.")
    size: int = Field(ge=0, description="Size in bytes.")
