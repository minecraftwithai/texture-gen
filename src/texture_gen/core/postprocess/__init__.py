"""Post-processing that gives textures the Minecraft look.

Default order (built by SPEC-011 from ``PostSpec``):
``remove_orphans → outline → apply_light → make_seamless (blocks) → clamp_palette``.
"""

from texture_gen.core.postprocess.alpha import solid, with_alpha_of
from texture_gen.core.postprocess.clamp import clamp_palette
from texture_gen.core.postprocess.light import apply_light
from texture_gen.core.postprocess.orphans import remove_orphans
from texture_gen.core.postprocess.outline import OutlineMode, outline, silhouette_edge
from texture_gen.core.postprocess.seamless import SeamlessMethod, make_seamless

__all__ = [
    "OutlineMode",
    "SeamlessMethod",
    "apply_light",
    "clamp_palette",
    "make_seamless",
    "outline",
    "remove_orphans",
    "silhouette_edge",
    "solid",
    "with_alpha_of",
]
