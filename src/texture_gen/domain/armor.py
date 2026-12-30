"""Armor as it is worn: the texture that goes around the body (SPEC-039)."""

from typing import Literal

from pydantic import Field

from texture_gen.domain.base import DomainModel
from texture_gen.domain.color import SNAKE_CASE

ArmorPiece = Literal["helmet", "chestplate", "leggings", "boots"]
ArmorLayer = Literal["outer", "leggings", "full"]
Body = Literal["wide", "slim"]
ARMOR_PREFIX = "models/armor/"
"""Where the game keeps worn armor before Minecraft 1.21.2."""

ARMOR_MODELS: dict[ArmorLayer, str] = {
    "outer": "armor_outer",
    "leggings": "armor_leggings",
    "full": "armor_full",
}
"""The model each layer is painted on."""
PIECES: dict[ArmorPiece, tuple[str, ...]] = {
    "helmet": ("helmet", "helmet_outer"),
    "chestplate": ("chestplate", "right_sleeve", "left_sleeve"),
    "leggings": ("belt", "right_legging", "left_legging"),
    "boots": ("right_boot", "left_boot"),
}
"""The parts of the models that each piece shows."""


class ArmorSpec(DomainModel):
    """A texture of worn armor: whose it is and how to show it."""

    material: str = Field(
        pattern=SNAKE_CASE,
        description="Name of the armor material: 'salamander' makes salamander_layer_1.png.",
    )
    layer: ArmorLayer = Field(
        description=(
            "'outer': helmet, chestplate and boots, on the model 'armor_outer'. 'leggings': on "
            "'armor_leggings'. The game wears both. 'full': everything in one texture with new "
            "3D parts (horns, shoulder pads), for GeckoLib: compose.model is 'armor_full' or "
            "{'parts': [...]} whose 'parent' is 'helmet', 'chestplate', 'right_sleeve'..."
        )
    )
    body: Body = Field(
        default="wide", description="Arms of the player in the preview: 4 or 3 pixels wide."
    )
    show: tuple[ArmorPiece, ...] = Field(
        default=(), description="Pieces worn in the preview. Empty: all that the layer has."
    )

    @property
    def pieces(self) -> tuple[ArmorPiece, ...]:
        """The pieces this texture has."""
        if self.layer == "leggings":
            return ("leggings",)
        if self.layer == "outer":
            return ("helmet", "chestplate", "boots")
        return ("helmet", "chestplate", "leggings", "boots")
