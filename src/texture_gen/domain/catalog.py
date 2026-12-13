"""What the tool offers, as served to Claude: generators and palette presets (SPEC-011)."""

from typing import Annotated, Any

from pydantic import Field

from texture_gen.domain.base import DomainModel
from texture_gen.domain.color import Ramp


class GeneratorInfo(DomainModel):
    """What Claude needs to use a generator (served by the ``list_generators`` tool)."""

    name: str = Field(description="Registered name, used in 'faces.<face>.generator'.")
    description: str = Field(description="First line of the generator docstring.")
    params_schema: dict[str, Any] = Field(description="JSON Schema of the parameters.")
    example: dict[str, Any] = Field(description="Valid example parameters.")


class PaletteInfo(DomainModel):
    """A named palette preset (served by the ``list_palettes`` tool)."""

    name: str = Field(description="Preset name, used in 'palette.preset'.")
    ramps: tuple[Annotated[Ramp, Field(min_length=1)], ...] = Field(
        description="Color ramps of the preset, each ordered from darkest to lightest."
    )
