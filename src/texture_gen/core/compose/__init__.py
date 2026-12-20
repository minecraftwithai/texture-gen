"""Compose mode (SPEC-018): shapes, materials and layers into a Minecraft-style texture.

Pure (NumPy only); the vanilla textures of ``'vanilla:'`` patterns are passed in.
"""

from texture_gen.core.compose.materials import (
    base_color,
    material_ramp,
    material_rng,
    pattern_field,
    pattern_levels,
    vanilla_texture_of,
)
from texture_gen.core.compose.paint import (
    NO_MATERIAL,
    colorize,
    compose,
    compose_maps,
    compose_palette,
    emissive_layer,
    layer_mask,
    layer_pieces,
    material_levels,
    mirrored,
    paint_layers,
    resolve_references,
    shading_offsets,
    vanilla_patterns,
)
from texture_gen.core.compose.rasterize import rasterize

__all__ = [
    "NO_MATERIAL",
    "base_color",
    "colorize",
    "compose",
    "compose_maps",
    "compose_palette",
    "emissive_layer",
    "layer_mask",
    "layer_pieces",
    "material_levels",
    "material_ramp",
    "material_rng",
    "mirrored",
    "paint_layers",
    "pattern_field",
    "pattern_levels",
    "rasterize",
    "resolve_references",
    "shading_offsets",
    "vanilla_patterns",
    "vanilla_texture_of",
]
