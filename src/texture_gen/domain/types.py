"""Type aliases and enums shared by every layer."""

from enum import StrEnum

import numpy as np
from numpy.typing import NDArray

type RGBAImage = NDArray[np.uint8]
"""An RGBA image: ``uint8`` array with shape ``(H, W, 4)``."""


class TextureKind(StrEnum):
    """What the texture is for.

    An inventory item, a block, an entity (mob) atlas, a particle or the pieces of a screen.
    """

    ITEM = "item"
    BLOCK = "block"
    ENTITY = "entity"
    PARTICLE = "particle"
    GUI = "gui"


class Mode(StrEnum):
    """How the texture is made: a reference image, a vanilla texture or a drawing.

    ``compose`` paints layers of grids and of shapes filled with materials (SPEC-018, SPEC-022).
    """

    REFERENCE = "reference"
    VANILLA = "vanilla"
    COMPOSE = "compose"


class Face(StrEnum):
    """Block face. ``all`` applies to every face that has no specific entry."""

    ALL = "all"
    TOP = "top"
    BOTTOM = "bottom"
    SIDE = "side"
    FRONT = "front"
    BACK = "back"


class LightDirection(StrEnum):
    """Where the light comes from when shading (Minecraft convention: top_left)."""

    TOP_LEFT = "top_left"
    TOP = "top"
    LEFT = "left"


class Severity(StrEnum):
    """Severity of a validation issue. Only ``error`` makes a report fail."""

    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
