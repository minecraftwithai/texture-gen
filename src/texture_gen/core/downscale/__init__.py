"""Downscale strategies (Strategy + Registry): nearest, box, mode and edge_aware.

Importing this package registers the built-in strategies.
"""

from texture_gen.core.downscale.base import (
    Downscaler,
    default_method,
    get_downscaler,
    list_downscalers,
    register_downscaler,
)
from texture_gen.core.downscale.simple import box, nearest
from texture_gen.core.downscale.vote import edge_aware, mode

__all__ = [
    "Downscaler",
    "box",
    "default_method",
    "edge_aware",
    "get_downscaler",
    "list_downscalers",
    "mode",
    "nearest",
    "register_downscaler",
]
