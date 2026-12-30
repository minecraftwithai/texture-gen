"""Entity models (moldes): the boxes of a mob and where each face falls on its atlas (SPEC-020).

Coordinates follow Blockbench: one unit is one texture pixel, y goes up with the feet at
``y = 0``, the mob looks towards ``-z`` and ``+x`` is the mob's right side.
"""

from enum import StrEnum
from typing import Self

from pydantic import Field, NonNegativeInt, PositiveInt, model_validator

from texture_gen.domain.base import DomainModel
from texture_gen.domain.color import SNAKE_CASE
from texture_gen.domain.sizes import MAX_SIZE
from texture_gen.errors import SpecError

# Plain aliases (not ``type``): they stay inline in the JSON Schema, without undocumented $defs.
Vec3 = tuple[float, float, float]
Size3 = tuple[NonNegativeInt, NonNegativeInt, NonNegativeInt]
UV = tuple[NonNegativeInt, NonNegativeInt]


class CubeFace(StrEnum):
    """A face of a box, named from the mob's point of view (``right`` is the mob's right)."""

    FRONT = "front"
    BACK = "back"
    LEFT = "left"
    RIGHT = "right"
    TOP = "top"
    BOTTOM = "bottom"


class PartFace(StrEnum):
    """Faces a compose layer can target: one face, the ``sides`` strip or ``all`` six."""

    FRONT = "front"
    BACK = "back"
    LEFT = "left"
    RIGHT = "right"
    TOP = "top"
    BOTTOM = "bottom"
    SIDES = "sides"
    ALL = "all"


class CubeSpec(DomainModel):
    """One box of a part, with Minecraft's box UV layout."""

    origin: Vec3 = Field(description="Minimum corner (x, y, z) of the box, in pixels.")
    size: Size3 = Field(description="Width (x), height (y) and depth (z) of the box, in pixels.")
    uv: UV | None = Field(
        default=None,
        description=(
            "Top-left corner (u, v) of the box's layout on the atlas. Null: placed "
            "automatically (new models)."
        ),
    )
    mirror: bool = Field(
        default=False, description="Mirror the texture (left and right faces swap)."
    )
    inflate: float = Field(
        default=0.0, ge=0.0, description="Grow the box by this much on every side (texture kept)."
    )

    @property
    def layout(self) -> tuple[int, int]:
        """``uv``, which must be set (see ``pack_uvs``).

        Raises:
            SpecError: The box has no ``uv`` yet.
        """
        if self.uv is None:
            msg = "the box has no 'uv': place the model's boxes first (pack_uvs)"
            raise SpecError(msg)
        return self.uv


class PartSpec(DomainModel):
    """A named part of the model (head, body, an arm...): boxes that move together."""

    name: str = Field(pattern=SNAKE_CASE, description="Part name, e.g. 'head', 'left_arm'.")
    pivot: Vec3 = Field(default=(0.0, 0.0, 0.0), description="Point the part rotates around.")
    rotation: Vec3 = Field(
        default=(0.0, 0.0, 0.0), description="Rotation (x, y, z) in degrees, around the pivot."
    )
    cubes: tuple[CubeSpec, ...] = Field(min_length=1, description="The part's boxes.")
    overlay: bool = Field(
        default=False,
        description="Outer layer that may have holes (a hat, a jacket): not every pixel painted.",
    )


class ModelSpec(DomainModel):
    """A model: its parts and the size of the texture atlas they are mapped to."""

    texture_width: PositiveInt | None = Field(
        default=None,
        le=MAX_SIZE,
        description="Atlas width in pixels. Null: the smallest that fits.",
    )
    texture_height: PositiveInt | None = Field(
        default=None,
        le=MAX_SIZE,
        description="Atlas height in pixels. Null: the smallest that fits.",
    )
    parts: tuple[PartSpec, ...] = Field(min_length=1, description="The parts of the model.")

    @property
    def atlas(self) -> tuple[int, int]:
        """``(height, width)`` of the atlas, which must be set (see ``pack_uvs``).

        Raises:
            SpecError: The size is not set yet.
        """
        if self.texture_height is None or self.texture_width is None:
            msg = "the model has no atlas size yet: place its boxes first (pack_uvs)"
            raise SpecError(msg)
        return self.texture_height, self.texture_width

    @model_validator(mode="after")
    def _unique_parts(self) -> Self:
        names = [part.name for part in self.parts]
        repeated = sorted({name for name in names if names.count(name) > 1})
        if repeated:
            msg = f"part names must be unique, repeated: {', '.join(repeated)}"
            raise ValueError(msg)
        return self

    def part(self, name: str) -> PartSpec:
        """The part called ``name``.

        Raises:
            KeyError: No such part; the message lists the valid ones.
        """
        for part in self.parts:
            if part.name == name:
                return part
        valid = ", ".join(part.name for part in self.parts)
        msg = f"model has no part {name!r}: use one of {valid}"
        raise KeyError(msg)


FaceRect = tuple[int, int, int, int]


class CubeInfo(DomainModel):
    """Where the faces of one box fall on the atlas (what list_models shows)."""

    index: int = Field(ge=0, description="Box index inside the part ('cube' of a layer).")
    size: Size3 = Field(description="Width, height and depth of the box.")
    faces: dict[CubeFace, FaceRect] = Field(
        description="Atlas rectangle [u, v, width, height] of each face; a layer with 'part' "
        "and 'face' draws in that face's own coordinates (0..width-1, 0..height-1)."
    )
    sides: FaceRect = Field(description="Rectangle of the four sides as one strip ('sides').")


class PartInfo(DomainModel):
    """A part of a model and its boxes."""

    name: str = Field(description="Part name, for a layer's 'part'.")
    overlay: bool = Field(description="Outer layer that may have holes.")
    cubes: tuple[CubeInfo, ...] = Field(description="The part's boxes.")


class ModelInfo(DomainModel):
    """A model the tool can paint (mode='compose', kind='entity')."""

    name: str = Field(description="Model name, for compose.model.")
    texture: str = Field(description="Vanilla texture it replaces, e.g. 'entity/zombie/zombie'.")
    width: int = Field(description="Atlas width in pixels.")
    height: int = Field(description="Atlas height in pixels.")
    parts: tuple[PartInfo, ...] = Field(description="The parts, with the face rectangles.")
