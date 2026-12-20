"""What ``analyze_reference`` returns: the color groups of a reference image (SPEC-019)."""

from pathlib import Path

from pydantic import Field

from texture_gen.domain.base import DomainModel
from texture_gen.domain.color import Color


class ReferenceColor(DomainModel):
    """One color group of the reference: use it as ``'ref:<index>'`` or in a 'region' shape."""

    index: int = Field(ge=0, description="Group number: 0 is the largest area.")
    color: Color = Field(description="Average color of the group.")
    share: float = Field(ge=0.0, le=1.0, description="Fraction of the visible pixels.")


class ReferenceAnalysis(DomainModel):
    """Color groups of a prepared reference image and the preview sheet that shows them."""

    path: Path = Field(description="The analyzed image.")
    colors: tuple[ReferenceColor, ...] = Field(description="Groups, largest first.")
    preview_path: Path = Field(description="Sheet: the image, the group map and the swatches.")
