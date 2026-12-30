"""How an item is held in the preview (SPEC-024): the numbers of a Minecraft item model."""

from typing import Annotated, Literal

from pydantic import Field

from texture_gen.domain.base import DomainModel

HeldParent = Literal["handheld", "generated"]
_Shift = Annotated[float, Field(ge=-80, le=80)]


class ItemDisplay(DomainModel):
    """One entry of the ``display`` of an item model, for the right hand."""

    rotation: tuple[float, float, float] = Field(
        description="Rotation (x, y, z) in degrees; z leans the item, 0 -90 0 turns it sideways."
    )
    translation: tuple[_Shift, _Shift, _Shift] = Field(
        description="Shift (x, y, z) of the item's center in model pixels (16 = one block)."
    )
    scale: float = Field(gt=0, le=4, description="Size; 1 makes the texture one block wide.")


class HandPose(DomainModel):
    """A custom pose: what is left out comes from ``parent``."""

    parent: HeldParent = Field(default="handheld", description="Parent of the item's model.")
    thirdperson: ItemDisplay | None = Field(
        default=None, description="'thirdperson_righthand' of the model: what other players see."
    )
    firstperson: ItemDisplay | None = Field(
        default=None, description="'firstperson_righthand' of the model: the player's own view."
    )
