"""Ready-made drawings to edit (SPEC-025): imported pixel art or a texture of the user's game."""

from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from texture_gen.domain.base import Area, DomainModel
from texture_gen.domain.color import Color

EMPTY_CELL = "."
"""Grid character that paints nothing."""
LEGEND_KEY_PATTERN = r"^[!-\-/-~]$"
"""One visible ASCII character other than ``.``."""
SPRITE_NAME_PATTERN = r"^([a-z][a-z0-9_]*|(block|item|particle|gui)/[a-z0-9_]+(/[a-z0-9_]+)*)$"
"""An imported sprite (``club_1``) or a vanilla texture (``item/mace``)."""
MAX_SPRITE_SIDE = 256
"""Largest side of a drawing read from an image (the game's largest mob texture)."""
MAX_SPRITE_COLORS = 64
"""Most colors of the texture of an imported model: the legend keeps room for new ones."""
MAX_MEASURED_SIDE = 128
"""Largest side found without help; more pixels need 'pixels' (or an exact enlargement)."""

LegendKey = Annotated[str, Field(pattern=LEGEND_KEY_PATTERN)]


class Sprite(DomainModel):
    """A drawing as text: rows of characters and the color of each one."""

    name: str = Field(description="How a 'sprite' layer refers to it.")
    rows: tuple[str, ...] = Field(
        min_length=1, description="One character per pixel, top to bottom; '.' is transparent."
    )
    legend: dict[LegendKey, Color] = Field(description="The color of each character.")

    @model_validator(mode="after")
    def _is_a_drawing(self) -> Self:
        if len({len(row) for row in self.rows}) != 1 or not self.rows[0]:
            msg = "every row of a sprite needs the same number of characters (at least 1)"
            raise ValueError(msg)
        unknown = set("".join(self.rows)) - self.legend.keys() - {EMPTY_CELL}
        if unknown:
            msg = f"the sprite uses {sorted(unknown)}, which are not in its legend"
            raise ValueError(msg)
        return self

    @property
    def width(self) -> int:
        """Columns of the drawing."""
        return len(self.rows[0])

    @property
    def height(self) -> int:
        """Rows of the drawing."""
        return len(self.rows)


class SpriteImport(DomainModel):
    """What ``import_pixel_art`` returns."""

    sprites: tuple[Sprite, ...] = Field(description="The drawings found, left to right.")
    preview_path: Path = Field(description="Sheet: each drawing in the image and as it was read.")


class SpriteShape(DomainModel):
    """A ready-made drawing, edited without rewriting its rows (SPEC-025).

    The steps are applied in this order: box, colors, straighten, flip, rotate, position.
    """

    type: Literal["sprite"] = Field(default="sprite", description="Shape kind.")
    name: str = Field(
        pattern=SPRITE_NAME_PATTERN,
        description=(
            "The drawing: a name returned by import_pixel_art (e.g. 'club_1') or a texture of "
            "the game (e.g. 'item/mace', 'gui/widgets' with a 'box'). It brings its own colors."
        ),
    )
    box: Area | None = Field(
        default=None,
        description=(
            "Take only this part of the drawing, [x, y, width, height] in its pixels. Several "
            "layers with different boxes move the parts of a drawing on their own."
        ),
    )
    straighten: bool = Field(
        default=False,
        description=(
            "Bring a slanted drawing (weapon, tool) to exactly 45 degrees by sliding whole "
            "columns or rows: no color is added and no pixel is lost."
        ),
    )
    flip: Literal["none", "x", "y"] = Field(
        default="none", description="Turn it over left-right ('x') or top-bottom ('y')."
    )
    rotate: Literal[0, 90, 180, 270] = Field(default=0, description="Clockwise rotation.")
    x: int | None = Field(
        default=None, description="Left edge on the canvas. Null: centered (0 on a mob's part)."
    )
    y: int | None = Field(
        default=None, description="Top edge on the canvas. Null: centered (0 on a mob's part)."
    )
    colors: dict[LegendKey, Color] = Field(
        default_factory=dict,
        description="New colors for characters of the drawing's own legend, e.g. {'a': '#231415'}.",
    )
