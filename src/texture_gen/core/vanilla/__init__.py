"""Vanilla base (SPEC-016): recolor a texture of the game, keeping its drawing."""

from texture_gen.core.vanilla.recolor import (
    candidate_mask,
    color_counts,
    recolor,
    select_colors,
    transfer,
)

__all__ = ["candidate_mask", "color_counts", "recolor", "select_colors", "transfer"]
