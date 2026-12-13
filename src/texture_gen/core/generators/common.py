"""Helpers shared by the generators: typed params and painting ramp indices."""

import numpy as np
from numpy.typing import NDArray

from texture_gen.domain.base import DomainModel
from texture_gen.domain.color import Ramp
from texture_gen.domain.types import RGBAImage

REFERENCE_SIZE = 16
"""Sizes in pixels given in parameters refer to a texture of this side."""

_OPAQUE = 255


def params_as[M: DomainModel](params: DomainModel, model: type[M]) -> M:
    """Narrow ``params`` to the generator's model (``run_generator`` already validated it).

    Raises:
        TypeError: If a generator is called directly with the wrong params model.
    """
    if not isinstance(params, model):
        msg = f"expected {model.__name__}, got {type(params).__name__}"
        raise TypeError(msg)
    return params


def ramp_rgb(ramp: Ramp) -> NDArray[np.uint8]:
    """The ramp colors as an ``(n, 3)`` sRGB array, dark to light."""
    return np.array([color.rgba[:3] for color in ramp], dtype=np.uint8)


def paint(ramp: Ramp, indices: NDArray[np.intp]) -> RGBAImage:
    """Opaque image whose pixels are ``ramp[indices]``."""
    out = np.full((*indices.shape, 4), _OPAQUE, dtype=np.uint8)
    out[..., :3] = ramp_rgb(ramp)[indices]
    return out
