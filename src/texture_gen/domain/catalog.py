"""What the tool offers, as served to Claude: the palette presets (SPEC-011)."""

from typing import Annotated

from pydantic import Field

from texture_gen.domain.base import DomainModel
from texture_gen.domain.color import Ramp


class PaletteInfo(DomainModel):
    """A named palette preset (served by the ``list_palettes`` tool)."""

    name: str = Field(description="Preset name, used in 'palette.preset'.")
    ramps: tuple[Annotated[Ramp, Field(min_length=1)], ...] = Field(
        description="Color ramps of the preset, each ordered from darkest to lightest."
    )
