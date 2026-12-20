"""``ComposeSpec``: a texture described as layers of shapes filled with materials (SPEC-018).

Coordinates are texture pixels: ``(0, 0)`` is the top-left corner of the canvas, x grows to the
right and y down. Area shapes (``rect``, ``ellipse``, ``polygon``) cover the pixels whose center
falls inside them; ``line`` and ``pixels`` take pixel indices (``[3, 5]`` is the pixel in column 3,
row 5).
"""

from typing import Annotated, Literal, Self

from pydantic import Field, PositiveFloat, model_validator

from texture_gen.domain.base import DomainModel
from texture_gen.domain.color import SNAKE_CASE, Color

PATTERN_PATTERN = r"^(flat|noise|vanilla:(block|item)/[a-z0-9_]+(/[a-z0-9_]+)*)$"
VANILLA_PATTERN_PREFIX = "vanilla:"

# Plain aliases (not ``type``): they stay inline in the JSON Schema, without undocumented $defs.
Point = tuple[float, float]
PixelPoint = tuple[int, int]


class MaterialSpec(DomainModel):
    """A material: a color ramp in the Minecraft style and a drawing that picks its shades."""

    color: Color = Field(description="Base (middle) tone of the material's ramp.")
    shades: int = Field(default=4, ge=2, le=8, description="Shades of the ramp, dark to light.")
    hue_shift: float = Field(
        default=0.08,
        ge=0.0,
        le=0.5,
        description="Hue rotation at the ends of the ramp: cooler shadows, warmer lights.",
    )
    contrast: float = Field(
        default=1.0, gt=0.0, le=3.0, description="Lightness spread of the ramp (1 = default)."
    )
    pattern: str = Field(
        default="flat",
        pattern=PATTERN_PATTERN,
        description=(
            "Drawing that picks the shade of each pixel. 'flat': the base tone; 'noise': soft "
            "random variation (from the seed); 'vanilla:<texture>': the light and dark drawing "
            "of a vanilla texture, tiled, e.g. 'vanilla:block/cobblestone' (cracked stone), "
            "'vanilla:block/oak_planks' (wood grain), 'vanilla:block/iron_block' (metal)."
        ),
    )
    pattern_strength: float = Field(
        default=1.0,
        ge=0.0,
        le=1.0,
        description="How much the pattern varies the shades: 0 = only the base tone, 1 = all.",
    )


class Fill(DomainModel):
    """The whole canvas."""

    type: Literal["fill"] = Field(default="fill", description="Shape kind.")


class Rect(DomainModel):
    """Rectangle from ``(x, y)`` (top-left corner) with ``width × height`` pixels."""

    type: Literal["rect"] = Field(default="rect", description="Shape kind.")
    x: float = Field(description="Left edge, in pixels.")
    y: float = Field(description="Top edge, in pixels.")
    width: PositiveFloat = Field(description="Width in pixels.")
    height: PositiveFloat = Field(description="Height in pixels.")


class Ellipse(DomainModel):
    """Ellipse centered at ``(cx, cy)`` (e.g. 8, 8 is the middle of a 16 px canvas)."""

    type: Literal["ellipse"] = Field(default="ellipse", description="Shape kind.")
    cx: float = Field(description="Center x, in pixels.")
    cy: float = Field(description="Center y, in pixels.")
    rx: PositiveFloat = Field(description="Horizontal radius, in pixels.")
    ry: PositiveFloat = Field(description="Vertical radius, in pixels.")


class Polygon(DomainModel):
    """Closed polygon through corner coordinates (even-odd rule)."""

    type: Literal["polygon"] = Field(default="polygon", description="Shape kind.")
    points: tuple[Point, ...] = Field(
        min_length=3, description="Vertices [[x, y], ...], at least 3, in pixel coordinates."
    )


class Line(DomainModel):
    """Polyline through pixel centers: [[1, 14], [14, 1]] is a one-pixel diagonal."""

    type: Literal["line"] = Field(default="line", description="Shape kind.")
    points: tuple[Point, ...] = Field(
        min_length=2, description="Pixels [[x, y], ...] the line goes through, at least 2."
    )
    width: PositiveFloat = Field(default=1.0, description="Line width in pixels.")


class Pixels(DomainModel):
    """Single pixels: an escape hatch for details (eyes, sparkles)."""

    type: Literal["pixels"] = Field(default="pixels", description="Shape kind.")
    points: tuple[PixelPoint, ...] = Field(
        min_length=1, description="Pixels [[x, y], ...] to paint."
    )


Shape = Annotated[Fill | Rect | Ellipse | Polygon | Line | Pixels, Field(discriminator="type")]


class LayerSpec(DomainModel):
    """One layer: a shape painted with a material (or erased), on top of the layers before it."""

    shape: Shape = Field(
        default_factory=Fill,
        description="Where to paint: fill, rect, ellipse, polygon, line or pixels (by 'type').",
    )
    material: str | None = Field(
        default=None,
        pattern=SNAKE_CASE,
        description="Name of a material in 'materials'. Required unless 'erase' is true.",
    )
    shading: Literal["flat", "bevel", "dome"] = Field(
        default="flat",
        description=(
            "Light from the top left. 'flat': only the pattern; 'bevel': lighter top/left edge, "
            "darker bottom/right edge; 'dome': lighter toward the top left of the shape."
        ),
    )
    mirror: Literal["none", "x", "y"] = Field(
        default="none",
        description="Also paint the shape mirrored left-right ('x') or top-bottom ('y').",
    )
    erase: bool = Field(default=False, description="Make the shape transparent instead.")

    @model_validator(mode="after")
    def _material_or_erase(self) -> Self:
        if self.erase and self.material is not None:
            msg = "an erase layer takes no 'material': remove it, or set erase to false"
            raise ValueError(msg)
        return self


MaterialName = Annotated[str, Field(pattern=SNAKE_CASE)]


class ComposeSpec(DomainModel):
    """A texture made of layers (mode='compose'): the way to create new things.

    Materials give the look (vanilla drawing + a color ramp); layers say where each one goes.
    Layers are painted in order, so later ones cover earlier ones.
    """

    materials: dict[MaterialName, MaterialSpec] = Field(
        min_length=1, description="Named materials, e.g. {'stone': {...}, 'ruby': {...}}."
    )
    layers: tuple[LayerSpec, ...] = Field(
        min_length=1, description="Layers, painted in order (later ones on top)."
    )
    version: str | None = Field(
        default=None,
        description=(
            "Minecraft version of the 'vanilla:' patterns. Null: the newest installed; it is "
            "pinned when generating, so the saved spec reproduces the texture."
        ),
    )

    @model_validator(mode="after")
    def _layers_use_known_materials(self) -> Self:
        known = ", ".join(f"'{name}'" for name in self.materials)
        for index, layer in enumerate(self.layers):
            if layer.material is None and not layer.erase:
                msg = f"layers[{index}] needs 'material' (one of {known}) or erase: true"
                raise ValueError(msg)
            if layer.material is not None and layer.material not in self.materials:
                msg = (
                    f"layers[{index}] uses material {layer.material!r}, which is not defined: "
                    f"use one of {known}"
                )
                raise ValueError(msg)
        return self
