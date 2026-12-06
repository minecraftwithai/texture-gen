"""sRGB <-> OKLab conversion (Björn Ottosson's OKLab), vectorized over the last axis.

Math runs in ``float64`` for accuracy; results are returned as ``float32``.
"""

import numpy as np
from numpy.typing import ArrayLike, NDArray

from texture_gen.domain.color import Color

type FloatArray = NDArray[np.float32]

_CHANNEL_MAX = 255.0
_SRGB_KNEE = 0.04045
_LINEAR_KNEE = 0.0031308

_RGB_TO_LMS = np.array(
    [
        [0.4122214708, 0.5363325363, 0.0514459929],
        [0.2119034982, 0.6806995451, 0.1073969566],
        [0.0883024619, 0.2817188376, 0.6299787005],
    ]
)
_LMS_TO_LAB = np.array(
    [
        [0.2104542553, 0.7936177850, -0.0040720468],
        [1.9779984951, -2.4285922050, 0.4505937099],
        [0.0259040371, 0.7827717662, -0.8086757660],
    ]
)
_LAB_TO_LMS = np.array(
    [
        [1.0, 0.3963377774, 0.2158037573],
        [1.0, -0.1055613458, -0.0638541728],
        [1.0, -0.0894841775, -1.2914855480],
    ]
)
_LMS_TO_RGB = np.array(
    [
        [4.0767416621, -3.3077115913, 0.2309699292],
        [-1.2684380046, 2.6097574011, -0.3413193965],
        [-0.0041960863, -0.7034186147, 1.7076147010],
    ]
)


def _to_linear(srgb: NDArray[np.float64]) -> NDArray[np.float64]:
    return np.where(srgb <= _SRGB_KNEE, srgb / 12.92, ((srgb + 0.055) / 1.055) ** 2.4)


def _to_gamma(linear: NDArray[np.float64]) -> NDArray[np.float64]:
    safe = np.maximum(linear, 0.0)
    return np.where(safe <= _LINEAR_KNEE, safe * 12.92, 1.055 * safe ** (1.0 / 2.4) - 0.055)


def srgb_to_oklab(rgb: ArrayLike) -> FloatArray:
    """Convert sRGB colors to OKLab.

    Args:
        rgb: Array ``(..., 3)``. Integer arrays are read as 0-255, float arrays as 0-1.

    Returns:
        ``float32`` array ``(..., 3)`` with ``L`` (0-1), ``a`` and ``b``.
    """
    arr = np.asarray(rgb)
    srgb = arr / _CHANNEL_MAX if np.issubdtype(arr.dtype, np.integer) else arr.astype(np.float64)
    lms = _to_linear(srgb) @ _RGB_TO_LMS.T
    return np.asarray(np.cbrt(lms) @ _LMS_TO_LAB.T, dtype=np.float32)


def oklab_to_linear_rgb(lab: ArrayLike) -> NDArray[np.float64]:
    """Convert OKLab to linear sRGB without clipping (values outside 0-1 are out of gamut).

    Args:
        lab: Array ``(..., 3)`` of OKLab colors.

    Returns:
        ``float64`` array ``(..., 3)`` of linear RGB.
    """
    lms = (np.asarray(lab, dtype=np.float64) @ _LAB_TO_LMS.T) ** 3
    return np.asarray(lms @ _LMS_TO_RGB.T, dtype=np.float64)


def oklab_to_srgb(lab: ArrayLike) -> FloatArray:
    """Convert OKLab colors to sRGB, clipped to the gamut.

    Args:
        lab: Array ``(..., 3)`` of OKLab colors.

    Returns:
        ``float32`` array ``(..., 3)`` of sRGB in 0-1.
    """
    return np.clip(_to_gamma(oklab_to_linear_rgb(lab)), 0.0, 1.0).astype(np.float32)


def delta_e(a: ArrayLike, b: ArrayLike) -> FloatArray:
    """Perceptual color difference ΔE_OK: Euclidean distance in OKLab, broadcast over ``(..., 3)``.

    Args:
        a: OKLab colors.
        b: OKLab colors, broadcastable against ``a``.

    Returns:
        ``float32`` distances with the broadcast shape minus the last axis.
    """
    diff = np.asarray(a, dtype=np.float32) - np.asarray(b, dtype=np.float32)
    return np.sqrt(np.sum(diff * diff, axis=-1)).astype(np.float32)


def color_to_oklab(color: Color) -> FloatArray:
    """Return the OKLab ``(L, a, b)`` of a color (alpha is ignored)."""
    return srgb_to_oklab(np.array(color.rgba[:3], dtype=np.uint8))


def oklab_to_color(lab: ArrayLike) -> Color:
    """Return the opaque sRGB color closest to an OKLab value (clipped to the gamut, rounded)."""
    r, g, b = (int(v) for v in np.rint(oklab_to_srgb(lab) * _CHANNEL_MAX))
    return Color.from_rgba(r, g, b)
