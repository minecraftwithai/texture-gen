"""Downscaler protocol, registry and the cell grid shared by the strategies."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

import numpy as np
from numpy.typing import NDArray

from texture_gen.core.color.oklab import oklab_to_srgb, srgb_to_oklab
from texture_gen.core.color.quantize import ALPHA_THRESHOLD
from texture_gen.domain.color import Palette
from texture_gen.domain.types import RGBAImage, TextureKind
from texture_gen.errors import ReferenceImageError, SpecError

_OPAQUE = 255
_CHANNEL_MAX = 255.0
_CHUNK_ROWS = 256


class Downscaler(Protocol):
    """Reduces an RGBA image to ``(size, size, 4)`` with binary alpha, palette applied if given."""

    def __call__(self, img: RGBAImage, size: int, palette: Palette | None = None) -> RGBAImage:
        """Return the ``(size, size, 4)`` reduction of ``img``."""
        ...


_DOWNSCALERS: dict[str, Downscaler] = {}
_DEFAULT_METHOD = {
    TextureKind.ITEM: "edge_aware",
    TextureKind.BLOCK: "box",
    TextureKind.PARTICLE: "box",
    TextureKind.GUI: "box",
    TextureKind.ENTITY: "box",  # entities are never downscaled yet (SPEC-017); keeps resolve total
}


def register_downscaler[D: Downscaler](name: str) -> Callable[[D], D]:
    """Register a downscaler under ``name``.

    Raises:
        ValueError: If the name is already registered.
    """
    if name in _DOWNSCALERS:
        msg = f"downscaler {name!r} is already registered"
        raise ValueError(msg)

    def decorator(downscaler: D) -> D:
        _DOWNSCALERS[name] = downscaler
        return downscaler

    return decorator


def list_downscalers() -> list[str]:
    """Return the registered downscaler names, sorted."""
    return sorted(_DOWNSCALERS)


def get_downscaler(name: str) -> Downscaler:
    """Return the downscaler registered as ``name``.

    Raises:
        SpecError: If no downscaler has that name (the message lists the options).
    """
    try:
        return _DOWNSCALERS[name]
    except KeyError:
        available = ", ".join(list_downscalers())
        msg = f"unknown downscaler {name!r}: set downscale.method to one of: {available}"
        raise SpecError(msg) from None


def default_method(kind: TextureKind) -> str:
    """Downscaler used for ``method='auto'``: ``edge_aware`` for items, ``box`` for blocks."""
    return _DEFAULT_METHOD[kind]


# --------------------------------------------------------------------------- grid


def cell_edges(n: int, size: int) -> NDArray[np.intp]:
    """Cell boundaries along an axis of ``n`` pixels split into ``size`` cells (``n >= size``)."""
    return np.floor(np.linspace(0, n, size + 1)).astype(np.intp)


def check_size(img: RGBAImage, size: int) -> None:
    """Validate that ``img`` can be reduced to ``size``.

    Raises:
        ValueError: If ``size < 1``.
        ReferenceImageError: If the image is smaller than ``size`` on some side.
    """
    if size < 1:
        msg = f"size must be >= 1, got {size}"
        raise ValueError(msg)
    height, width = img.shape[:2]
    if height < size or width < size:
        msg = (
            f"the reference is {width}x{height} px but must be at least {size} px on each side: "
            "use a larger reference or a smaller texture size"
        )
        raise ReferenceImageError(msg)


@dataclass(frozen=True)
class Grid:
    """Which output cell each input pixel falls in.

    Attributes:
        size: Output side.
        cell_id: ``(H, W)`` cell index, ``row * size + col``.
        counts: Pixels per cell, ``(size * size,)``.
    """

    size: int
    cell_id: NDArray[np.intp]
    counts: NDArray[np.intp]

    @property
    def n_cells(self) -> int:
        """Number of output cells."""
        return self.size * self.size

    def count(self, mask: NDArray[np.bool_]) -> NDArray[np.intp]:
        """Pixels per cell where ``mask`` is true."""
        return np.bincount(self.cell_id[mask], minlength=self.n_cells)


def make_grid(img: RGBAImage, size: int) -> Grid:
    """Build the cell grid of ``img`` for a ``(size, size)`` output; validates the sizes."""
    check_size(img, size)
    height, width = img.shape[:2]
    rows = np.repeat(np.arange(size), np.diff(cell_edges(height, size)))
    cols = np.repeat(np.arange(size), np.diff(cell_edges(width, size)))
    cell_id = rows[:, None] * size + cols[None, :]
    counts = np.bincount(cell_id.ravel(), minlength=size * size)
    return Grid(size=size, cell_id=cell_id, counts=counts)


# --------------------------------------------------------------------------- helpers


def opaque_mask(img: RGBAImage) -> NDArray[np.bool_]:
    """Pixels that count as opaque (alpha >= 128)."""
    return img[..., 3] >= ALPHA_THRESHOLD


def lightness(img: RGBAImage) -> NDArray[np.float32]:
    """OKLab ``L`` of every pixel, computed in row chunks to bound memory."""
    out = np.empty(img.shape[:2], dtype=np.float32)
    for start in range(0, img.shape[0], _CHUNK_ROWS):
        rows = slice(start, start + _CHUNK_ROWS)
        out[rows] = srgb_to_oklab(img[rows, :, :3])[..., 0]
    return out


def mean_rgb(img: RGBAImage, grid: Grid, mask: NDArray[np.bool_]) -> NDArray[np.uint8]:
    """Per-cell mean color, in OKLab, of the pixels where ``mask`` is true (black if none).

    Returns:
        ``(n_cells, 3)`` sRGB colors.
    """
    sums = np.zeros((grid.n_cells, 3), dtype=np.float64)
    counts = np.zeros(grid.n_cells, dtype=np.float64)
    for start in range(0, img.shape[0], _CHUNK_ROWS):
        rows = slice(start, start + _CHUNK_ROWS)
        selected = mask[rows]
        ids = grid.cell_id[rows][selected]
        lab = srgb_to_oklab(img[rows][selected][:, :3]).astype(np.float64)
        for channel in range(3):
            sums[:, channel] += np.bincount(ids, weights=lab[:, channel], minlength=grid.n_cells)
        counts += np.bincount(ids, minlength=grid.n_cells)
    means = sums / np.maximum(counts, 1.0)[:, None]
    return np.rint(oklab_to_srgb(means) * _CHANNEL_MAX).astype(np.uint8)


def assemble(rgb: NDArray[np.uint8], opaque: NDArray[np.bool_], size: int) -> RGBAImage:
    """Build the output image from per-cell colors and opacity (transparent cells are zeros)."""
    out = np.zeros((size * size, 4), dtype=np.uint8)
    out[opaque, :3] = rgb[opaque]
    out[opaque, 3] = _OPAQUE
    return out.reshape(size, size, 4)
