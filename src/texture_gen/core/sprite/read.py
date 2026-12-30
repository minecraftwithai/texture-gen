"""Turn images into sprites: rows of characters and their colors (SPEC-025)."""

import string
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from scipy import ndimage

from texture_gen.core.color.oklab import srgb_to_oklab
from texture_gen.core.color.quantize import ALPHA_THRESHOLD
from texture_gen.core.preprocess import AutoRemover
from texture_gen.core.reference import cluster_colors
from texture_gen.core.sprite.pixelgrid import exact_scale, find_grid, sample_cells
from texture_gen.domain.color import Color
from texture_gen.domain.sprite import (
    EMPTY_CELL,
    MAX_MEASURED_SIDE,
    MAX_SPRITE_SIDE,
    Sprite,
)
from texture_gen.domain.types import RGBAImage
from texture_gen.errors import ReferenceImageError

CHARACTERS = (
    string.ascii_lowercase + string.ascii_uppercase + string.digits
) + "#$%&*+-/:;<=>?@^_|~!"
"""Characters given to colors, in order."""
MEASURED_COLORS = 20
"""Colors kept by default when the pixels were measured (each cell has a slightly other color)."""
MIN_CLARITY = 0.2
"""Clarity of the grid below which the image is not pixel art (photos give less than 0.1, uneven
and noisy pixel art more than 0.3)."""
REAL_SIDE = 64
"""An image up to this size is taken as it is: a drawing at its real size."""
MIN_BLOCK_SIDE = 16
"""A block whose drawing is coarser than its pixels is not read smaller than this."""
GAP_SHARE = 0.03
"""Half the gap that separates two drawings, as a share of the image's longest side."""
MIN_GAP = 2.5
SPECK_SHARE = 1 / 128
"""Side of the largest speck ignored, as a share of the image's longest side."""
SMALL_DRAWING = 0.02
"""Drawings with less than this share of the largest one's area are leftovers."""

type Mask = NDArray[np.bool_]


@dataclass(frozen=True, eq=False)
class ReadDrawing:
    """One drawing of an image: the crop it came from and its pixels."""

    source: RGBAImage
    pixels: RGBAImage


def sprite_from_pixels(name: str, img: RGBAImage) -> Sprite:
    """Write an image at its real size as text, one character per color, dark to light.

    See-through pixels keep their alpha: the same color with another alpha is another character.

    Raises:
        ReferenceImageError: More colors than characters, or nothing visible.
    """
    visible = img[..., 3] > 0
    if not visible.any():
        msg = f"{name}: nothing visible to turn into a drawing"
        raise ReferenceImageError(msg)
    colors, labels = np.unique(img[visible], axis=0, return_inverse=True)
    if len(colors) > len(CHARACTERS):
        msg = f"{name} has {len(colors)} colors, more than the {len(CHARACTERS)} a legend holds"
        raise ReferenceImageError(msg)
    order = np.argsort(np.asarray(srgb_to_oklab(colors[:, :3]))[:, 0], kind="stable")
    char_of = np.empty(len(colors), dtype="<U1")
    char_of[order] = list(CHARACTERS[: len(colors)])
    cells = np.full(img.shape[:2], EMPTY_CELL, dtype="<U1")
    cells[visible] = char_of[labels.reshape(-1)]
    legend = {
        CHARACTERS[rank]: Color.from_rgba(*(int(v) for v in colors[index]))
        for rank, index in enumerate(order)
    }
    return Sprite(name=name, rows=tuple("".join(row) for row in cells), legend=legend)


def _crop(img: RGBAImage, mask: Mask) -> RGBAImage:
    """The pixels of ``mask`` in their bounding box, the rest transparent."""
    rows, cols = np.flatnonzero(mask.any(axis=1)), np.flatnonzero(mask.any(axis=0))
    box = slice(rows[0], rows[-1] + 1), slice(cols[0], cols[-1] + 1)
    out = img[box].copy()
    out[~mask[box]] = 0
    return out


def _groups(visible: Mask) -> list[Mask]:
    """The drawings of an image, left to right: what is close together is one drawing."""
    reach = max(MIN_GAP, GAP_SHARE * max(visible.shape))
    near = np.asarray(ndimage.distance_transform_edt(~visible)) <= reach
    labels, count = ndimage.label(near)
    masks = [visible & (labels == index) for index in range(1, count + 1)]
    largest = max(int(mask.sum()) for mask in masks)
    kept = [mask for mask in masks if mask.sum() >= SMALL_DRAWING * largest]
    return sorted(kept, key=lambda mask: int(np.flatnonzero(mask.any(axis=0))[0]))


def _without_specks(visible: Mask) -> Mask:
    labels, _ = ndimage.label(visible)
    areas = np.bincount(labels.reshape(-1))
    large = areas > (SPECK_SHARE * max(visible.shape)) ** 2
    large[0] = False
    return np.asarray(large[labels]) if large.any() else visible


def _fewer_colors(img: RGBAImage, colors: int) -> RGBAImage:
    """``img`` with at most ``colors`` colors; as it is when it already has so few."""
    if len(np.unique(img[img[..., 3] > 0], axis=0)) <= colors:
        return img
    clusters = cluster_colors(img, colors)
    out = np.zeros_like(img)
    for index, color in enumerate(clusters.colors):
        out[clusters.labels == index] = color.rgba
    return out


def _is_real_size(img: RGBAImage) -> bool:
    """Whether an image without a grid is a large drawing at its real size: few exact colors."""
    colors = np.unique(img[img[..., 3] >= ALPHA_THRESHOLD][:, :3], axis=0)
    return max(img.shape[:2]) <= MAX_SPRITE_SIDE and len(colors) <= len(CHARACTERS)


def _measured(sources: list[RGBAImage], pixels: int | None) -> tuple[list[RGBAImage], bool]:
    """The drawings of an image at their real size, and whether they already were.

    A plain piece shows no grid of its own: it takes the cell size of the clearest drawing.
    """
    grids = [find_grid(source, pixels) for source in sources]
    index, best = max(enumerate(grids), key=lambda item: item[1].clarity)
    if pixels is None and best.clarity < MIN_CLARITY:
        if all(_is_real_size(source) for source in sources):
            return sources, True
        msg = (
            "this image has no clear pixel grid (a photo, a smooth drawing, or more than "
            f"{MAX_MEASURED_SIDE} pixels per side): follow it with analyze_reference, or pass "
            "'pixels', the number of pixels on the drawing's longest side"
        )
        raise ReferenceImageError(msg)
    cell = sources[index].shape[0] / (len(best.rows) - 1)
    out = []
    for source, grid in zip(sources, grids, strict=True):
        if pixels is None and grid.clarity < MIN_CLARITY:
            count = max(1, round(max(source.shape[:2]) / cell))
            out.append(sample_cells(source, find_grid(source, count)))
        else:
            out.append(sample_cells(source, grid))
    return out, False


def _real_size(img: RGBAImage, *, whole: bool) -> tuple[RGBAImage, bool]:
    """Undo an exact enlargement; also tells whether the image is now at its real size."""
    scale = exact_scale(img)
    if whole:
        side = min(img.shape[:2])
        scale = max(
            (k for k in range(1, scale + 1) if scale % k == 0 and side // k >= MIN_BLOCK_SIDE),
            default=1,
        )
    small = img[::scale, ::scale]
    return small, max(small.shape[:2]) <= REAL_SIDE or scale > 1


def read_drawings(
    img: RGBAImage, *, colors: int | None = None, pixels: int | None = None, whole: bool = False
) -> list[ReadDrawing]:
    """Read the drawings of a pixel art image at their real size.

    Args:
        img: The image, at any enlargement.
        colors: Most colors per drawing. By default all of them when the enlargement is exact,
            else ``MEASURED_COLORS``.
        pixels: Pixels on the longest side of each drawing; by default they are measured.
        whole: Take the whole image as one drawing, background included (blocks).

    Returns:
        The drawings, left to right.

    Raises:
        ReferenceImageError: Nothing visible, no pixel grid, or a drawing over 256 pixels.
    """
    exact = False
    if pixels is None:
        img, exact = _real_size(img, whole=whole)
    if not whole:
        img = AutoRemover()(img)
    visible = img[..., 3] > 0 if exact else img[..., 3] >= ALPHA_THRESHOLD
    if not exact:
        visible = _without_specks(visible)
    if not visible.any():
        msg = "nothing visible is left without the background: is this the right image?"
        raise ReferenceImageError(msg)
    masks = [np.ones_like(visible)] if whole else _groups(visible)
    sources = [_crop(img, mask) for mask in masks]
    # an exact enlargement of something that is not pixel art (a photo) is measured again
    exact = exact and all(max(source.shape[:2]) <= MAX_SPRITE_SIDE for source in sources)
    drawings = sources
    if not exact:
        drawings, exact = _measured(sources, pixels)
    limit = colors or (len(CHARACTERS) if exact else MEASURED_COLORS)
    found = []
    for source, small in zip(sources, drawings, strict=True):
        if max(small.shape[:2]) > MAX_SPRITE_SIDE:
            msg = (
                f"the drawing has {small.shape[1]}x{small.shape[0]} pixels, more than "
                f"{MAX_SPRITE_SIDE}: pass a smaller 'pixels', or crop the image"
            )
            raise ReferenceImageError(msg)
        found.append(ReadDrawing(source, _fewer_colors(small, limit)))
    return found
