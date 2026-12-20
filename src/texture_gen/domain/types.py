"""Type aliases and enums shared by every layer."""

from enum import StrEnum

import numpy as np
from numpy.typing import NDArray

type RGBAImage = NDArray[np.uint8]
"""An RGBA image: ``uint8`` array with shape ``(H, W, 4)``."""


class TextureKind(StrEnum):
    """What the texture is for: an inventory item, a block face or an entity (mob) atlas."""

    ITEM = "item"
    BLOCK = "block"
    ENTITY = "entity"


class Mode(StrEnum):
    """How the texture is made: procedural, reference image, vanilla texture or layers.

    ``compose`` draws layers of shapes filled with materials (SPEC-018).
    """

    DESCRIBE = "describe"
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
