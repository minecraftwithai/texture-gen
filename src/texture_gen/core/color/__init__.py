"""Color math in OKLab: conversions, ramps with hue shift, quantization and palette presets."""

from texture_gen.core.color.extract import extract_palette
from texture_gen.core.color.oklab import delta_e, oklab_to_srgb, srgb_to_oklab
from texture_gen.core.color.presets import get_preset, list_presets, register_preset
from texture_gen.core.color.quantize import quantize, quantize_indices
from texture_gen.core.color.ramp import build_ramp, shift_ramp_hues
from texture_gen.core.color.resolve import resolve_palette

__all__ = [
    "build_ramp",
    "delta_e",
    "extract_palette",
    "get_preset",
    "list_presets",
    "oklab_to_srgb",
    "quantize",
    "quantize_indices",
    "register_preset",
    "resolve_palette",
    "shift_ramp_hues",
    "srgb_to_oklab",
]
