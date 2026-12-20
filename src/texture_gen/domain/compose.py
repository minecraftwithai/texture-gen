"""``ComposeSpec``: a texture described as layers of shapes filled with materials (SPEC-018).

Coordinates are texture pixels: ``(0, 0)`` is the top-left corner of the canvas, x grows to the
right and y down. Area shapes (``rect``, ``ellipse``, ``polygon``) cover the pixels whose center
falls inside them; ``line`` and ``pixels`` take pixel indices (``[3, 5]`` is the pixel in column 3,
row 5).
"""

from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import Field, NonNegativeInt, PositiveFloat, PositiveInt, model_validator

from texture_gen.domain.base import DomainModel
from texture_gen.domain.color import SNAKE_CASE, Color
from texture_gen.domain.model import ModelSpec, PartFace

PATTERN_PATTERN = r"^(flat|noise|vanilla:(block|item)/[a-z0-9_]+(/[a-z0-9_]+)*)$"
VANILLA_PATTERN_PREFIX = "vanilla:"
REF_PREFIX = "ref:"
REF_PATTERN = r"^ref:[0-9]+$"

# Plain aliases (not ``type``): they stay inline in the JSON Schema, without undocumented $defs.
Point = tuple[float, float]
PixelPoint = tuple[int, int]
RefColor = Annotated[str, Field(pattern=REF_PATTERN)]
"""A color group of the reference image, ``'ref:N'`` (SPEC-019)."""


def ref_index(color: object) -> int | None:
    """``N`` of a ``'ref:N'`` color, else ``None``."""
    if isinstance(color, str) and color.startswith(REF_PREFIX):
        return int(color.removeprefix(REF_PREFIX))
    return None


class MaterialSpec(DomainModel):
    """A material: a color ramp in the Minecraft style and a drawing that picks its shades."""

    color: Color | RefColor = Field(
        description=(
            "Base (middle) tone of the material's ramp: '#RRGGBB', or 'ref:N' for color group N "
            "of the reference image (see analyze_reference)."
        )
    )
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
    emissive: bool = Field(
        default=False,
        description=(
            "Entities: also write this material's pixels to '<name>_emissive.png', the layer "
            "that glows in the dark (eyes, cracks with light)."
        ),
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


class Region(DomainModel):
    """Pixels where the reference image is one of the given color groups (SPEC-019).

    The image is stretched over the box (default: the whole canvas) and each pixel takes the
    group with the most area in it.
    """

    type: Literal["region"] = Field(default="region", description="Shape kind.")
    colors: tuple[NonNegativeInt, ...] = Field(
        min_length=1, description="Color groups of the reference, e.g. [0, 2]."
    )
    x: int | None = Field(default=None, description="Left edge of the box, in pixels.")
    y: int | None = Field(default=None, description="Top edge of the box, in pixels.")
    width: PositiveInt | None = Field(default=None, description="Box width in pixels.")
    height: PositiveInt | None = Field(default=None, description="Box height in pixels.")

    @model_validator(mode="after")
    def _whole_box(self) -> Self:
        given = [v is not None for v in (self.x, self.y, self.width, self.height)]
        if any(given) and not all(given):
            msg = "a region box needs all of x, y, width and height (or none: the whole canvas)"
            raise ValueError(msg)
        return self

    @property
    def box(self) -> tuple[int, int, int, int] | None:
        """``(x, y, width, height)``, or ``None`` for the whole canvas."""
        if self.x is None or self.y is None or self.width is None or self.height is None:
            return None
        return self.x, self.y, self.width, self.height


Shape = Annotated[
    Fill | Rect | Ellipse | Polygon | Line | Pixels | Region, Field(discriminator="type")
]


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
    part: str | None = Field(
        default=None,
        pattern=SNAKE_CASE,
        description=(
            "Entities: paint on this part of the model (see list_models). The shape's "
            "coordinates are then local to each face: (0, 0) is the face's top-left pixel."
        ),
    )
    face: PartFace = Field(
        default=PartFace.ALL,
        description=(
            "With 'part': which face of its boxes: front, back, left, right, top, bottom, "
            "'sides' (the four sides as one strip) or 'all' (each face on its own)."
        ),
    )
    cube: NonNegativeInt | None = Field(
        default=None, description="With 'part': only this box of the part (default: all)."
    )

    @model_validator(mode="after")
    def _material_or_erase(self) -> Self:
        if self.erase and self.material is not None:
            msg = "an erase layer takes no 'material': remove it, or set erase to false"
            raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def _face_needs_part(self) -> Self:
        if self.part is None and (self.face is not PartFace.ALL or self.cube is not None):
            msg = "'face' and 'cube' choose where on a part to paint: set 'part' too"
            raise ValueError(msg)
        return self


MaterialName = Annotated[str, Field(pattern=SNAKE_CASE)]
ModelName = Annotated[str, Field(pattern=SNAKE_CASE)]


class ReferenceGuide(DomainModel):
    """Reference image that guides a compose texture (SPEC-019): colors and regions, not pixels."""

    path: Path = Field(description="Path to the reference image (PNG, JPG or WebP).")
    background: Literal["auto", "none", "alpha", "border_flood", "rembg"] = Field(
        default="auto",
        description="Background removal, as in mode='reference' ('auto': alpha or border color).",
    )
    crop: Literal["auto", "none", "center"] = Field(
        default="auto", description="Cropping, as in mode='reference' ('auto': items only)."
    )
    padding: float = Field(
        default=0.0, ge=0.0, le=0.5, description="Margin around the cropped subject."
    )
    colors: int = Field(
        default=6, ge=2, le=16, description="Color groups to split the image into ('ref:N')."
    )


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
    reference: ReferenceGuide | None = Field(
        default=None,
        description=(
            "Image to follow: enables 'ref:N' colors and 'region' shapes, and adds a "
            "REFERENCE | RESULT row and 'reference_distance' to the report."
        ),
    )
    model: ModelName | ModelSpec | None = Field(
        default=None,
        description=(
            "Entities (required with kind='entity'): the model to paint. A vanilla model by name "
            "('iron_golem', 'zombie', 'creeper'; see list_models), or a new one: {'parts': "
            "[{'name': 'body', 'pivot': [0, 12, 0], 'cubes': [{'origin': [-4, 6, -3], "
            "'size': [8, 12, 6]}]}]}, its boxes placed on the atlas automatically. The atlas "
            "takes the model's size; a '<name>.bbmodel' for Blockbench is written too."
        ),
    )
    version: str | None = Field(
        default=None,
        description=(
            "Minecraft version of the 'vanilla:' patterns. Null: the newest installed; it is "
            "pinned when generating, so the saved spec reproduces the texture."
        ),
    )

    @model_validator(mode="after")
    def _references_need_an_image(self) -> Self:
        if self.reference is not None:
            return self
        for name, material in self.materials.items():
            if ref_index(material.color) is not None:
                msg = (
                    f"material {name!r} uses {material.color!r}, which needs 'reference' "
                    "(the image whose color groups 'ref:N' refers to)"
                )
                raise ValueError(msg)
        for index, layer in enumerate(self.layers):
            if isinstance(layer.shape, Region):
                msg = f"layers[{index}] is a 'region' shape, which needs 'reference' (an image)"
                raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def _parts_need_a_model(self) -> Self:
        if self.model is not None:
            return self
        for index, layer in enumerate(self.layers):
            if layer.part is not None:
                msg = f"layers[{index}] paints part {layer.part!r}, which needs 'model'"
                raise ValueError(msg)
        return self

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
