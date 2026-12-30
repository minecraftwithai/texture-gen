"""How an item is held (SPEC-024, SPEC-031): the numbers of a Minecraft item model."""

from typing import Annotated, Literal

from pydantic import Field

from texture_gen.domain.base import DomainModel
from texture_gen.domain.color import SNAKE_CASE
from texture_gen.domain.model import Vec3

HeldParent = Literal["handheld", "generated"]
Tip = Literal["up", "down", "north", "south", "east", "west"]
MAX_DISPLAY_SCALE = 4.0
"""The game reads larger ones as this."""
_Shift = Annotated[float, Field(ge=-80, le=80)]


class ItemDisplay(DomainModel):
    """One entry of the ``display`` of an item model, for the right hand."""

    rotation: tuple[float, float, float] = Field(
        description="Rotation (x, y, z) in degrees; z leans the item, 0 -90 0 turns it sideways."
    )
    translation: tuple[_Shift, _Shift, _Shift] = Field(
        description="Shift (x, y, z) of the item's center in model pixels (16 = one block)."
    )
    scale: float = Field(
        gt=0, le=MAX_DISPLAY_SCALE, description="Size; 1 makes the texture one block wide."
    )


class HandPose(DomainModel):
    """A custom pose: what is left out comes from ``parent``."""

    parent: HeldParent = Field(default="handheld", description="Parent of the item's model.")
    thirdperson: ItemDisplay | None = Field(
        default=None, description="'thirdperson_righthand' of the model: what other players see."
    )
    firstperson: ItemDisplay | None = Field(
        default=None, description="'firstperson_righthand' of the model: the player's own view."
    )


class HeldModel(DomainModel):
    """How a 3D item (kind='item' with compose.model) is held."""

    grip: Vec3 | None = Field(
        default=None,
        description=(
            "Point (x, y, z) of the model that goes in the hand, e.g. the middle of the handle. "
            "Null: the middle of the model, near its base."
        ),
    )
    tip: Tip = Field(
        default="up",
        description=(
            "Where the end away from the hand points in the model: 'up'/'down' (y), "
            "'north'/'south' (-z/+z), 'east'/'west' (+x/-x). A mob's weapon often points 'north'."
        ),
    )
    icon: str | None = Field(
        default=None,
        pattern=SNAKE_CASE,
        description=(
            "Name of the flat item texture shown in the inventory, on the ground and in frames, "
            "e.g. 'ogre_club'. Null: the 3D model is shown there too."
        ),
    )
    thirdperson: ItemDisplay | None = Field(
        default=None,
        description=(
            "Custom pose for other players, of the model held by the grip with its tip up. Null: "
            "[0, -90, 10], [0, -1.2, 1.2], scale 0.85 or less for long models."
        ),
    )
    firstperson: ItemDisplay | None = Field(
        default=None,
        description=(
            "The same for the player's own view. Null: [0, -90, -28], [-0.8, 0.4, -1.5], scale "
            "0.46 or less."
        ),
    )
