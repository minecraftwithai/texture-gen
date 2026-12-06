"""Test helpers for color checks: OKLab hue/lightness of a Color, sets of RGB values."""

import math

import numpy as np

from texture_gen.core.color.oklab import color_to_oklab
from texture_gen.domain.color import Color

COOL_HUE_DEG = 264.0
WARM_HUE_DEG = 70.0


def lightness(color: Color) -> float:
    return float(color_to_oklab(color)[0])


def hue_deg(color: Color) -> float:
    _, a, b = color_to_oklab(color)
    return math.degrees(math.atan2(float(b), float(a))) % 360.0


def hue_distance(h1: float, h2: float) -> float:
    d = abs(h1 - h2) % 360.0
    return min(d, 360.0 - d)


def rgb_set(colors: list[Color] | tuple[Color, ...]) -> set[tuple[int, int, int]]:
    return {c.rgba[:3] for c in colors}


def opaque_rgb(img: np.ndarray) -> set[tuple[int, int, int]]:
    mask = img[..., 3] > 0
    return {tuple(int(v) for v in px) for px in img[mask][:, :3]}
