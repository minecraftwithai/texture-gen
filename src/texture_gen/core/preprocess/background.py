"""Background removal strategies (Strategy pattern) and their registry.

The AI remover (``rembg``) lives in ``infra`` because it does I/O; the application registers it.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol

import numpy as np
from scipy import ndimage

from texture_gen.core.color.oklab import delta_e, srgb_to_oklab
from texture_gen.core.color.quantize import ALPHA_THRESHOLD
from texture_gen.domain.types import RGBAImage
from texture_gen.errors import ReferenceImageError

DEFAULT_TOLERANCE = 0.06
"""Default ΔE_OK between a pixel and the border color for it to count as background."""
MIN_TRANSPARENT_FRACTION = 0.01
"""``auto`` trusts the image alpha when at least this fraction of pixels is transparent."""


class BackgroundRemover(Protocol):
    """Takes an RGBA image and returns a new one whose background has alpha 0."""

    def __call__(self, img: RGBAImage) -> RGBAImage:
        """Return a copy of ``img`` with the background made transparent."""
        ...


type RemoverFactory = Callable[..., BackgroundRemover]

_REMOVERS: dict[str, RemoverFactory] = {}


def register_remover[F: RemoverFactory](name: str) -> Callable[[F], F]:
    """Register a remover factory (usually the class) under ``name``.

    Raises:
        ValueError: If the name is already registered.
    """
    if name in _REMOVERS:
        msg = f"background remover {name!r} is already registered"
        raise ValueError(msg)

    def decorator(factory: F) -> F:
        _REMOVERS[name] = factory
        return factory

    return decorator


def list_removers() -> list[str]:
    """Return the registered remover names, sorted."""
    return sorted(_REMOVERS)


def get_remover(name: str, **kwargs: Any) -> BackgroundRemover:
    """Build the remover registered as ``name``.

    Args:
        name: Remover name, as in ``reference.background``.
        **kwargs: Options for the remover (e.g. ``tol`` for ``border_flood``).

    Raises:
        ReferenceImageError: If no remover has that name.
    """
    try:
        factory = _REMOVERS[name]
    except KeyError:
        available = ", ".join(list_removers())
        if name == "rembg":
            msg = (
                "background='rembg' is not available: it needs the optional 'bg' extra. "
                f"Use reference.background='auto' or 'border_flood' instead ({available})"
            )
        else:
            msg = (
                f"unknown background remover {name!r}: "
                f"set reference.background to one of: {available}"
            )
        raise ReferenceImageError(msg) from None
    return factory(**kwargs)


@register_remover("none")
class NoopRemover:
    """Keeps the image as it is."""

    def __call__(self, img: RGBAImage) -> RGBAImage:
        """Return an unchanged copy."""
        return img.copy()


@register_remover("alpha")
class AlphaRemover:
    """Trusts the alpha channel the image already has."""

    def __call__(self, img: RGBAImage) -> RGBAImage:
        """Return an unchanged copy: the existing alpha already marks the background."""
        return img.copy()


def _border(values: np.ndarray) -> np.ndarray:
    """The outermost ring of a 2D (or 2D + channels) array, flattened along the first axis."""
    return np.concatenate([values[0], values[-1], values[1:-1, 0], values[1:-1, -1]])


@register_remover("border_flood")
@dataclass(frozen=True)
class BorderFloodRemover:
    """Flood-fills the background from the image border, comparing colors in OKLab.

    Attributes:
        tol: Maximum ΔE_OK from the border color for a pixel to be background.
    """

    tol: float = DEFAULT_TOLERANCE

    def __call__(self, img: RGBAImage) -> RGBAImage:
        """Make every pixel connected to the border with the border color transparent."""
        out = img.copy()
        transparent = img[..., 3] < ALPHA_THRESHOLD
        lab = srgb_to_oklab(img[..., :3])
        border_opaque = ~_border(transparent)
        candidate = transparent.copy()
        if border_opaque.any():
            background_color = np.median(_border(lab)[border_opaque], axis=0)
            candidate |= delta_e(lab, background_color) <= self.tol
        labels, _ = ndimage.label(candidate)
        touching = np.unique(_border(labels))
        background = np.isin(labels, touching[touching > 0])
        out[background, 3] = 0
        return out


@register_remover("auto")
@dataclass(frozen=True)
class AutoRemover:
    """Uses the image alpha when it has real transparency, otherwise floods from the border.

    Attributes:
        tol: Tolerance passed to :class:`BorderFloodRemover`.
    """

    tol: float = DEFAULT_TOLERANCE

    def __call__(self, img: RGBAImage) -> RGBAImage:
        """Remove the background with the strategy that fits the image."""
        transparent = np.mean(img[..., 3] < ALPHA_THRESHOLD)
        if transparent >= MIN_TRANSPARENT_FRACTION:
            return AlphaRemover()(img)
        return BorderFloodRemover(self.tol)(img)
