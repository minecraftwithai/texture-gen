"""Pixel edits applied to an existing texture (patch tool)."""

from typing import Literal

from pydantic import Field, field_validator

from texture_gen.domain.base import DomainModel
from texture_gen.domain.color import Color, check_visible


class PixelEdit(DomainModel):
    """Set one pixel to a color, or make it transparent."""

    x: int = Field(ge=0, description="Column, 0 is the left edge.")
    y: int = Field(ge=0, description="Row, 0 is the top edge.")
    color: Color | Literal["transparent"] = Field(
        description="Hex color '#RRGGBB' ('#RRGGBBAA' to see through it), or 'transparent'."
    )

    @field_validator("color")
    @classmethod
    def _visible_only(cls, value: Color | str) -> Color | str:
        if isinstance(value, Color):
            check_visible(value, "pixel color")
        return value
