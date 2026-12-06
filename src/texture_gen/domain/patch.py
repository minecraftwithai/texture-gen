"""Pixel edits applied to an existing texture (patch tool)."""

from typing import Literal

from pydantic import Field, field_validator

from texture_gen.domain.base import DomainModel
from texture_gen.domain.color import Color

_OPAQUE = 255


class PixelEdit(DomainModel):
    """Set one pixel to an opaque color, or make it transparent."""

    x: int = Field(ge=0, description="Column, 0 is the left edge.")
    y: int = Field(ge=0, description="Row, 0 is the top edge.")
    color: Color | Literal["transparent"] = Field(
        description="Opaque hex color '#RRGGBB', or 'transparent'."
    )

    @field_validator("color")
    @classmethod
    def _opaque_only(cls, value: Color | str) -> Color | str:
        if isinstance(value, Color) and value.rgba[3] != _OPAQUE:
            msg = (
                f"pixel colors must be opaque (alpha is 0 or 255), got {value.to_hex()!r}: "
                "use '#RRGGBB' or 'transparent'"
            )
            raise ValueError(msg)
        return value
