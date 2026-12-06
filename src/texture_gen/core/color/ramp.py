"""Color ramps: shades of one color, dark to light, with hue shift (cool shadows, warm lights)."""

import math
from collections.abc import Sequence

import numpy as np

from texture_gen.core.color.oklab import color_to_oklab, oklab_to_color, oklab_to_linear_rgb
from texture_gen.domain.color import Color

COOL_HUE = math.radians(264.0)
"""OKLCh hue that shadows rotate toward (blue)."""
WARM_HUE = math.radians(70.0)
"""OKLCh hue that highlights rotate toward (yellow)."""
L_MIN = 0.15
L_MAX = 0.95
HALF_SPAN = 0.18
"""OKLab lightness between the base and the farthest end of the ramp, at ``contrast=1``."""

_GAMUT_TOLERANCE = 1e-4  # float32 OKLab input
_GAMUT_ITERATIONS = 24


def ramp_positions(steps: int) -> list[float]:
    """Signed position of each shade relative to the base, in [-1, 1].

    The base sits at index ``(steps - 1) // 2`` (position 0); the farthest end is at -1 or 1.
    """
    base = (steps - 1) // 2
    reach = max(base, steps - 1 - base)
    return [0.0 if reach == 0 else (i - base) / reach for i in range(steps)]


def _rotate_toward(hue: float, anchor: float, amount: float) -> float:
    diff = (anchor - hue + math.pi) % math.tau - math.pi
    return hue + math.copysign(min(abs(diff), amount), diff)


def _in_gamut(lightness: float, chroma: float, hue: float) -> bool:
    lab = (lightness, chroma * math.cos(hue), chroma * math.sin(hue))
    rgb = oklab_to_linear_rgb(lab)
    return bool(np.all((rgb >= -_GAMUT_TOLERANCE) & (rgb <= 1.0 + _GAMUT_TOLERANCE)))


def _fit_chroma(lightness: float, chroma: float, hue: float) -> float:
    """Largest chroma <= ``chroma`` that keeps the color inside the sRGB gamut."""
    if _in_gamut(lightness, chroma, hue):
        return chroma
    low, high = 0.0, chroma
    for _ in range(_GAMUT_ITERATIONS):
        mid = (low + high) / 2.0
        low, high = (mid, high) if _in_gamut(lightness, mid, hue) else (low, mid)
    return low


def _shade(lightness: float, chroma: float, hue: float, position: float, hue_shift: float) -> Color:
    anchor = COOL_HUE if position < 0 else WARM_HUE
    new_hue = _rotate_toward(hue, anchor, hue_shift * math.tau * abs(position))
    new_chroma = _fit_chroma(lightness, chroma, new_hue)
    return oklab_to_color(
        (lightness, new_chroma * math.cos(new_hue), new_chroma * math.sin(new_hue))
    )


def _lightness_targets(base: float, positions: Sequence[float], contrast: float) -> list[float]:
    """Lightness of each shade, kept strictly increasing inside [L_MIN, L_MAX]."""
    targets = [base + p * HALF_SPAN * contrast for p in positions]
    low, high = targets[0], targets[-1]
    room = L_MAX - L_MIN
    if high - low > room:
        targets = [L_MIN + (t - low) * room / (high - low) for t in targets]
    if targets[0] < L_MIN:
        targets = [t + L_MIN - targets[0] for t in targets]
    if targets[-1] > L_MAX:
        targets = [t - (targets[-1] - L_MAX) for t in targets]
    return targets


def _lch(color: Color) -> tuple[float, float, float]:
    lightness, a, b = (float(v) for v in color_to_oklab(color))
    return lightness, math.hypot(a, b), math.atan2(b, a)


def build_ramp(
    base: Color, steps: int, hue_shift: float = 0.08, contrast: float = 1.0
) -> list[Color]:
    """Build a ramp of shades around a base color, from darkest to lightest.

    Args:
        base: Middle tone; it sits at index ``(steps - 1) // 2``.
        steps: Number of shades (>= 2).
        hue_shift: Hue rotation at the ends, in turns (0.08 is about 29 degrees): shadows rotate
            toward blue, highlights toward yellow, proportionally to their distance from the base.
        contrast: Scales the lightness range (1.0 is the default spread; must be > 0).

    Returns:
        ``steps`` opaque colors with strictly increasing OKLab lightness, never pure black or white.

    Raises:
        ValueError: If ``steps < 2``, ``contrast <= 0`` or ``hue_shift < 0``.
    """
    if steps < 2:  # noqa: PLR2004
        msg = f"steps must be >= 2, got {steps}"
        raise ValueError(msg)
    if contrast <= 0:
        msg = f"contrast must be > 0, got {contrast}"
        raise ValueError(msg)
    if hue_shift < 0:
        msg = f"hue_shift must be >= 0, got {hue_shift}"
        raise ValueError(msg)
    lightness, chroma, hue = _lch(base)
    positions = ramp_positions(steps)
    targets = _lightness_targets(lightness, positions, contrast)
    return [_shade(t, chroma, hue, p, hue_shift) for t, p in zip(targets, positions, strict=True)]


def shift_ramp_hues(ramp: Sequence[Color], hue_shift: float) -> list[Color]:
    """Apply the ramp hue shift to existing shades (ordered dark to light), keeping their lightness.

    Used for ramps extracted from a reference: the colors stay, only the ends get cooler/warmer.

    Args:
        ramp: Shades ordered from darkest to lightest.
        hue_shift: Hue rotation at the ends, in turns (see :func:`build_ramp`).

    Returns:
        The shifted shades, same length and order.
    """
    positions = ramp_positions(len(ramp))
    return [_shade(*_lch(color), p, hue_shift) for color, p in zip(ramp, positions, strict=True)]
