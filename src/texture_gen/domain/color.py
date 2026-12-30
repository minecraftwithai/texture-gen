"""Color value objects and palette/ramp specs.

Only parsing, validation and formatting live here; color math is in ``core.color`` (SPEC-002).
"""

import re
from typing import Annotated, Self

from pydantic import ConfigDict, Field, RootModel, field_validator

from texture_gen.domain.base import DomainModel

SNAKE_CASE = r"^[a-z0-9_]+$"
_HEX_RE = re.compile(r"^#(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")
_OPAQUE_SUFFIX = "ff"
_CHANNEL_MAX = 255


def check_visible(color: Color, where: str) -> None:
    """Refuse a color that would paint nothing.

    Raises:
        ValueError: Alpha 0, with what to write instead.
    """
    if color.rgba[3] == 0:
        msg = (
            f"{where}: {color.to_hex()!r} is fully transparent; to leave pixels empty use '.' in "
            "a drawing, an 'erase' layer, or 'transparent' in an edit"
        )
        raise ValueError(msg)


class Color(RootModel[str]):
    """sRGB color as a hex string: '#RRGGBB' (opaque) or '#RRGGBBAA'.

    Stored normalized: lowercase, without the alpha byte when fully opaque.
    """

    model_config = ConfigDict(frozen=True)

    root: str = Field(
        description="Hex color '#RRGGBB' or '#RRGGBBAA'.",
        json_schema_extra={"pattern": _HEX_RE.pattern, "examples": ["#3fd4c8", "#3fd4c880"]},
    )

    @field_validator("root")
    @classmethod
    def _normalize(cls, value: str) -> str:
        if not _HEX_RE.fullmatch(value):
            msg = (
                f"invalid color {value!r}: use a hex color '#RRGGBB' or '#RRGGBBAA', e.g. '#3fd4c8'"
            )
            raise ValueError(msg)
        value = value.lower()
        if len(value) == len("#rrggbbaa") and value.endswith(_OPAQUE_SUFFIX):
            value = value[: len("#rrggbb")]
        return value

    @classmethod
    def from_rgba(cls, r: int, g: int, b: int, a: int = _CHANNEL_MAX) -> Self:
        """Build a color from 8-bit channels.

        Args:
            r: Red, 0-255.
            g: Green, 0-255.
            b: Blue, 0-255.
            a: Alpha, 0-255 (255 is opaque).

        Returns:
            The color.

        Raises:
            ValueError: If a channel is outside 0-255.
        """
        channels = (r, g, b, a)
        if any(not 0 <= c <= _CHANNEL_MAX for c in channels):
            msg = f"color channels must be in 0-255, got {channels}"
            raise ValueError(msg)
        return cls("#" + "".join(f"{c:02x}" for c in channels))

    @property
    def rgba(self) -> tuple[int, int, int, int]:
        """The color as ``(r, g, b, a)`` 8-bit channels."""
        digits = self.root[1:]
        alpha = int(digits[6:8], 16) if len(digits) == len("rrggbbaa") else _CHANNEL_MAX
        return int(digits[0:2], 16), int(digits[2:4], 16), int(digits[4:6], 16), alpha

    @property
    def solid(self) -> Self:
        """The same color, fully opaque."""
        return type(self).from_rgba(*self.rgba[:3])

    def to_hex(self) -> str:
        """Return the normalized hex string ('#rrggbb', or '#rrggbbaa' if not opaque)."""
        return self.root


class RampSpec(DomainModel):
    """A color ramp: shades of one base color, from dark to light."""

    base: Color = Field(description="Middle tone of the ramp.")
    steps: int = Field(default=4, ge=2, le=16, description="Number of shades, dark to light.")
    hue_shift: float = Field(
        default=0.08,
        ge=0.0,
        le=0.5,
        description="Hue rotation at the ends: shadows cooler, highlights warmer. 0 disables it.",
    )


class PaletteSpec(DomainModel):
    """Allowed colors: a preset, extra accent ramps and/or colors extracted from the reference."""

    preset: str | None = Field(
        default=None,
        pattern=SNAKE_CASE,
        description="Named palette preset, e.g. 'vanilla_stone'. List them with the palettes tool.",
    )
    accents: tuple[RampSpec, ...] = Field(
        default=(), description="Extra ramps added to the palette, e.g. the ore color."
    )
    extract: bool = Field(
        default=False, description="Extract colors from the reference image (mode='reference')."
    )
    max_colors: int | None = Field(
        default=None,
        ge=2,
        le=64,
        description="Maximum colors to extract. Null uses the default for the texture kind.",
    )
    ramp_hue_shift: float = Field(
        default=0.08,
        ge=0.0,
        le=0.5,
        description="Hue shift for ramps built from extracted colors (see RampSpec.hue_shift).",
    )


type Ramp = tuple[Color, ...]
"""Shades of one color, dark to light."""


class Palette(DomainModel):
    """Resolved set of allowed colors, kept as ramps (dark to light) so later steps can shade."""

    ramps: tuple[Annotated[Ramp, Field(min_length=1)], ...] = Field(
        min_length=1, description="Color ramps, each ordered from darkest to lightest."
    )

    @property
    def colors(self) -> tuple[Color, ...]:
        """Every distinct color of the palette, in ramp order."""
        return tuple(dict.fromkeys(color for ramp in self.ramps for color in ramp))
