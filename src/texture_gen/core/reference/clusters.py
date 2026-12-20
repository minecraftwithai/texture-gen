"""Color groups of a reference image, fitted to a canvas, and how far a texture strays from them."""

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from texture_gen.core.color.extract import kmeans_centers
from texture_gen.core.color.oklab import oklab_to_srgb, srgb_to_oklab
from texture_gen.core.color.quantize import ALPHA_THRESHOLD, nearest
from texture_gen.domain.color import Color
from texture_gen.domain.types import RGBAImage

type Labels = NDArray[np.int16]
type Floats = NDArray[np.float64]

BACKGROUND = -1
"""Label of transparent pixels (not in any group)."""
MAX_SAMPLE_SIDE = 256
"""Images are sampled down to this side before clustering (labels stay full size)."""

_CHANNEL_MAX = 255.0


@dataclass(frozen=True, eq=False)
class Clusters:
    """Color groups of an image.

    Attributes:
        colors: Average color of each group; index 0 has the largest area.
        shares: Fraction of the visible pixels in each group (same order).
        labels: Group of every pixel of the image, ``BACKGROUND`` where it is transparent.
    """

    colors: tuple[Color, ...]
    shares: tuple[float, ...]
    labels: Labels


def _labs(rgb: NDArray[np.uint8]) -> Floats:
    return np.asarray(srgb_to_oklab(rgb), dtype=np.float64)


def _centers(sample: NDArray[np.uint8], k: int) -> Floats:
    """At most ``k`` OKLab centers of the sampled colors (deterministic k-means)."""
    uniques, counts = np.unique(sample, axis=0, return_counts=True)
    labs = _labs(uniques)
    if len(uniques) <= k:
        return labs
    centers = kmeans_centers(labs, counts.astype(np.float64), k)
    rgb = np.unique(np.rint(oklab_to_srgb(centers) * _CHANNEL_MAX).astype(np.uint8), axis=0)
    return _labs(rgb)


def _color(lab: Floats) -> Color:
    r, g, b = (int(v) for v in np.rint(oklab_to_srgb(lab) * _CHANNEL_MAX))
    return Color.from_rgba(r, g, b)


def cluster_colors(img: RGBAImage, k: int) -> Clusters:
    """Split the visible colors of ``img`` into at most ``k`` groups, numbered by area.

    Args:
        img: RGBA image; pixels with alpha below ``ALPHA_THRESHOLD`` are background.
        k: Number of groups wanted (>= 1); fewer when the image has fewer colors.

    Returns:
        The groups (largest first, ties by color) and the label of every pixel.
    """
    visible = img[..., 3] >= ALPHA_THRESHOLD
    labels = np.full(img.shape[:2], BACKGROUND, dtype=np.int16)
    if not visible.any():
        return Clusters(colors=(), shares=(), labels=labels)
    step = -(-max(img.shape[:2]) // MAX_SAMPLE_SIDE)
    small = img[::step, ::step]
    sample = small[small[..., 3] >= ALPHA_THRESHOLD][:, :3]
    if len(sample) == 0:
        sample = img[visible][:, :3]
    centers = _centers(sample, k)
    raw = nearest(_labs(img[visible][:, :3]), centers)
    counts = np.bincount(raw, minlength=len(centers))
    colors = [_color(c) for c in centers]
    order = sorted(
        (i for i in range(len(centers)) if counts[i] > 0),
        key=lambda i: (-int(counts[i]), colors[i].to_hex()),
    )
    remap = np.full(len(centers), BACKGROUND, dtype=np.int16)
    remap[order] = np.arange(len(order), dtype=np.int16)
    labels[visible] = remap[raw]
    total = float(counts.sum())
    return Clusters(
        colors=tuple(colors[i] for i in order),
        shares=tuple(float(counts[i]) / total for i in order),
        labels=labels,
    )


def _edges(source: int, target: int) -> tuple[NDArray[np.intp], NDArray[np.intp]]:
    """Source range ``[start, stop)`` of each target cell (at least one source pixel)."""
    start = (np.arange(target) * source) // target
    stop = np.maximum(((np.arange(target) + 1) * source) // target, start + 1)
    return start.astype(np.intp), np.minimum(stop, source).astype(np.intp)


def fit_labels(labels: Labels, height: int, width: int, k: int) -> Labels:
    """Stretch a label map to ``height × width``: each cell takes the label with most area.

    Args:
        labels: Labels from :func:`cluster_colors` (``BACKGROUND`` = no group).
        height: Target height.
        width: Target width.
        k: Number of groups (labels are ``0..k-1``).

    Returns:
        The fitted labels; ties go to the background, then to the lower group.
    """
    r0, r1 = _edges(labels.shape[0], height)
    c0, c1 = _edges(labels.shape[1], width)
    classes = [BACKGROUND, *range(k)]
    votes = np.empty((len(classes), height, width), dtype=np.int64)
    for index, value in enumerate(classes):
        hits = np.pad((labels == value).astype(np.int64), ((1, 0), (1, 0)))
        total = hits.cumsum(axis=0).cumsum(axis=1)
        votes[index] = (
            total[np.ix_(r1, c1)] - total[np.ix_(r0, c1)] - total[np.ix_(r1, c0)]
        ) + total[np.ix_(r0, c0)]
    return np.asarray(np.array(classes, dtype=np.int16)[np.argmax(votes, axis=0)])


def reference_distance(img: RGBAImage, colors: Sequence[Color]) -> float:
    """Mean OKLab distance from the visible pixels of ``img`` to the nearest of ``colors``.

    Returns:
        0.0 when nothing is visible or no color is given.
    """
    pixels = img[img[..., 3] > 0][:, :3]
    if len(pixels) == 0 or not colors:
        return 0.0
    centers = _labs(np.array([c.rgba[:3] for c in colors], dtype=np.uint8))
    labs = _labs(pixels)
    dist = np.sqrt(np.min(np.sum((labs[:, None, :] - centers[None]) ** 2, axis=-1), axis=1))
    return float(dist.mean())
