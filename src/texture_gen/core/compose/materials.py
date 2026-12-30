"""Materials: a Minecraft-style ramp and a drawing field (flat, noise or a vanilla texture)."""

import zlib

import numpy as np
from numpy.typing import NDArray

from texture_gen.core.color.oklab import srgb_to_oklab
from texture_gen.core.color.ramp import build_ramp
from texture_gen.core.noise import fbm
from texture_gen.domain.color import Color, Ramp
from texture_gen.domain.compose import VANILLA_PATTERN_PREFIX, MaterialSpec
from texture_gen.domain.types import RGBAImage
from texture_gen.errors import SpecError

type Floats = NDArray[np.float64]

_NOISE_CELLS = 4
_NOISE_OCTAVES = 3
_NOISE_PERSISTENCE = 0.5
_LOW_PERCENTILE = 2.0
_HIGH_PERCENTILE = 98.0


def base_color(material: MaterialSpec) -> Color:
    """The material's base color.

    Raises:
        SpecError: The color is still a ``'ref:N'`` (run ``resolve_references`` first).
    """
    if isinstance(material.color, Color):
        return material.color
    msg = f"{material.color!r} is not resolved: the reference image was not analyzed"
    raise SpecError(msg)


def material_ramp(material: MaterialSpec) -> Ramp:
    """The material's shades, dark to light (``build_ramp`` of SPEC-002).

    With one shade it is the color as written: no ramp, so no lightness limits (SPEC-022).
    Every shade keeps the alpha of the color (SPEC-027).
    """
    color = base_color(material)
    if material.shades == 1:
        return (color,)
    ramp = build_ramp(color.solid, material.shades, material.hue_shift, material.contrast)
    return tuple(Color.from_rgba(*shade.rgba[:3], color.rgba[3]) for shade in ramp)


def vanilla_texture_of(material: MaterialSpec) -> str | None:
    """The vanilla texture a ``'vanilla:<texture>'`` pattern draws from, else ``None``."""
    if material.pattern.startswith(VANILLA_PATTERN_PREFIX):
        return material.pattern.removeprefix(VANILLA_PATTERN_PREFIX)
    return None


def material_rng(seed: int, name: str) -> np.random.Generator:
    """Random generator of one material, from the spec seed and the material name.

    The name (not the position) keeps it stable when the saved spec sorts its keys.
    """
    return np.random.default_rng([seed, zlib.crc32(name.encode("utf-8"))])


def _normalize(values: Floats, valid: NDArray[np.bool_]) -> Floats:
    """Scale ``values`` to [0, 1] by the 2nd-98th percentiles of the valid pixels (else 0.5)."""
    out = np.full(values.shape, 0.5)
    if not valid.any():
        return out
    low, high = np.percentile(values[valid], [_LOW_PERCENTILE, _HIGH_PERCENTILE])
    if high - low > 0:
        out[valid] = np.clip((values[valid] - low) / (high - low), 0.0, 1.0)
    return out


def _vanilla_field(texture: RGBAImage) -> Floats:
    """OKLab lightness of the first square frame of ``texture``, normalized to [0, 1]."""
    side = texture.shape[1]
    frame = texture[:side] if texture.shape[0] > side else texture
    lab = srgb_to_oklab(frame[..., :3].astype(np.float64) / 255.0)
    lightness = np.asarray(lab, dtype=np.float64)[..., 0]
    return _normalize(lightness, frame[..., 3] > 0)


def _tile(field: Floats, height: int, width: int) -> Floats:
    reps = (-(-height // field.shape[0]), -(-width // field.shape[1]))
    return np.asarray(np.tile(field, reps)[:height, :width])


def pattern_field(
    material: MaterialSpec,
    height: int,
    width: int,
    rng: np.random.Generator,
    vanilla: RGBAImage | None,
) -> Floats:
    """Drawing of a material over the canvas, in [0, 1] (0.5 = base tone).

    Args:
        material: The material.
        height: Canvas height.
        width: Canvas width.
        rng: The material's random generator (``'noise'``).
        vanilla: The texture of a ``'vanilla:'`` pattern (ignored otherwise).

    Returns:
        A ``(height, width)`` float field.
    """
    if material.pattern == "noise":
        side = max(height, width)
        noise = fbm(side, _NOISE_CELLS, _NOISE_OCTAVES, _NOISE_PERSISTENCE, rng)[:height, :width]
        return _normalize(np.asarray(noise), np.ones(noise.shape, dtype=bool))
    if vanilla is not None and vanilla_texture_of(material) is not None:
        return _tile(_vanilla_field(vanilla), height, width)
    return np.full((height, width), 0.5)


def pattern_levels(material: MaterialSpec, field: Floats) -> NDArray[np.int16]:
    """Ramp index of every pixel: the field spread over the shades by ``pattern_strength``.

    0.5 maps to the ramp's base tone (index ``(shades - 1) // 2``, as in ``build_ramp``).
    """
    span = material.shades - 1
    levels = span // 2 + np.rint((field - 0.5) * material.pattern_strength * span)
    return np.asarray(np.clip(levels, 0, span), dtype=np.int16)
