"""Directional shading: one ramp level up on edges facing the light, one down on the others."""

import numpy as np

from texture_gen.core.color.quantize import quantize_indices
from texture_gen.core.postprocess.ramps import NO_RAMP, neighbor, ramp_index
from texture_gen.domain.color import Palette
from texture_gen.domain.types import LightDirection, RGBAImage

type Offset = tuple[int, int]

_UP, _LEFT, _RIGHT, _DOWN = (-1, 0), (0, -1), (0, 1), (1, 0)
_SILHOUETTE = -2  # region id of silhouette pixels: differs from every ramp and from transparent
_SIDES: dict[LightDirection, tuple[tuple[Offset, ...], tuple[Offset, ...]]] = {
    LightDirection.TOP_LEFT: ((_UP, _LEFT), (_DOWN, _RIGHT)),
    LightDirection.TOP: ((_UP,), (_DOWN,)),
    LightDirection.LEFT: ((_LEFT,), (_RIGHT,)),
}


def apply_light(
    img: RGBAImage, palette: Palette, direction: LightDirection, wrap: bool = False
) -> RGBAImage:
    """Light the edges facing ``direction`` and shade the opposite ones, along each pixel's ramp.

    Silhouette pixels (a 4-neighbor transparent, or outside the canvas unless ``wrap``) are where
    the outline goes, so they keep their color and count as an edge for their inner neighbors.
    For the other pixels, an edge is a 4-neighbor of another ramp or on the silhouette. A pixel
    with an edge only on the light side goes 1 level up its ramp; only on the opposite side, 1
    level down; on both or neither, it stays. Levels stop at the ramp ends.

    Args:
        img: RGBA image ``(H, W, 4)``; it is quantized to ``palette`` first.
        palette: Ramps to move along.
        direction: Where the light comes from.
        wrap: Treat opposite borders as neighbors (seamless blocks).

    Returns:
        A new image with palette colors only and binary alpha.
    """
    index = ramp_index(palette)
    colors = quantize_indices(img, palette).astype(np.intp)
    opaque = colors >= 0
    safe = np.maximum(colors, 0)
    ramps = np.where(opaque, index.ramp_of[safe], NO_RAMP)
    silhouette = opaque & np.logical_or.reduce(
        [neighbor(ramps, dy, dx, wrap=wrap) == NO_RAMP for dy, dx in (_UP, _LEFT, _RIGHT, _DOWN)]
    )
    regions = np.where(silhouette, _SILHOUETTE, ramps)
    light_side, dark_side = _SIDES[direction]

    def facing(offsets: tuple[Offset, ...]) -> np.ndarray:
        return np.asarray(
            np.logical_or.reduce(
                [neighbor(regions, dy, dx, wrap=wrap) != regions for dy, dx in offsets]
            ),
            dtype=np.bool_,
        )

    lit, shaded = facing(light_side), facing(dark_side)
    step = np.where(lit & ~shaded, 1, 0) - np.where(shaded & ~lit, 1, 0)
    step = np.where(silhouette, 0, step)
    shifted = index.color_at(np.maximum(ramps, 0), index.level_of[safe] + step)
    out = np.zeros((*colors.shape, 4), dtype=np.uint8)
    out[opaque] = index.rgba[shifted[opaque]]
    return out
