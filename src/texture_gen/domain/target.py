"""Which Minecraft a mod is for, and what its files look like there (SPEC-036)."""

from dataclasses import dataclass
from typing import Literal

from pydantic import Field

from texture_gen.domain.base import DomainModel
from texture_gen.errors import SpecError

Loader = Literal["forge", "neoforge", "fabric"]
VERSION_NUMBER = r"^\d+\.\d+(\.\d+)?$"
OLDEST = "1.20.1"
"""The oldest version the tool writes files for."""

type _Number = tuple[int, ...]


class GameTarget(DomainModel):
    """The Minecraft version and the mod loader the files are for."""

    version: str | None = Field(
        default=None,
        pattern=VERSION_NUMBER,
        description=(
            "Minecraft version of the mod, e.g. '1.20.1': its game textures are used and its "
            "files are written. Null: the one set in the tool, else the newest installed."
        ),
    )
    loader: Loader | None = Field(
        default=None, description="Mod loader. Null: the one set in the tool, if any."
    )


@dataclass(frozen=True)
class GameRules:
    """What changes in the files from one Minecraft version to another.

    Attributes:
        item_definitions: Items need ``items/<name>.json`` (1.21.4).
        free_rotation: A box of an item or block turns any angle, around several axes (1.21.11).
            Before, around one axis and by -45, -22.5, 0, 22.5 or 45 degrees (1.21.6 already
            takes other angles there; the five are right in all of them).
        shelf: Items have a pose for the shelf (1.21.9).
        gui_sprites: The interface is one image per piece, with its borders (1.20.2).
        equipment: Folder of the files that describe worn armor; ``None``: code does (1.21.2).
        old_forge: The loaders of NeoForge are still called ``forge:`` (up to 1.20.1).
    """

    item_definitions: bool
    free_rotation: bool
    shelf: bool
    gui_sprites: bool
    equipment: str | None
    old_forge: bool


def _number(version: str) -> _Number:
    return tuple(int(part) for part in version.split("."))


def rules_for(version: str | None) -> GameRules:
    """The rules of a Minecraft version (``None``: the newest).

    Raises:
        SpecError: A version older than :data:`OLDEST`.
    """
    number: _Number = (10**6,) if version is None else _number(version)
    if number < _number(OLDEST):
        msg = f"Minecraft {version} is too old: the tool writes files for {OLDEST} and later"
        raise SpecError(msg)
    equipment = "equipment" if number >= (1, 21, 4) else "models/equipment"
    return GameRules(
        item_definitions=number >= (1, 21, 4),
        free_rotation=number >= (1, 21, 11),
        shelf=number >= (1, 21, 9),
        gui_sprites=number >= (1, 20, 2),
        equipment=equipment if number >= (1, 21, 2) else None,
        old_forge=number <= (1, 20, 1),
    )
