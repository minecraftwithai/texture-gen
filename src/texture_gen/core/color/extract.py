"""Palette extraction from an image: weighted k-means in OKLab, grouped into ramps by hue.

Deterministic by construction: no random initialization (farthest-point seeding from the most
frequent color), ties broken by index.
"""

import itertools
import math

import numpy as np
from numpy.typing import NDArray

from texture_gen.core.color.oklab import oklab_to_srgb, srgb_to_oklab
from texture_gen.core.color.quantize import ALPHA_THRESHOLD, nearest
from texture_gen.domain.color import Color, Palette, Ramp
from texture_gen.domain.types import RGBAImage
from texture_gen.errors import ReferenceImageError

ACHROMATIC_CHROMA = 0.03
"""Colors below this OKLab chroma are grouped together as greys."""
HUE_GAP = math.radians(30.0)
"""Hue gap that splits chromatic colors into different ramps."""

_MAX_ITERATIONS = 50
_CHANNEL_MAX = 255.0

type _Floats = NDArray[np.float64]


def _seed_centers(labs: _Floats, weights: _Floats, k: int) -> _Floats:
    chosen = [int(np.argmax(weights))]
    dist = np.sum((labs - labs[chosen[0]]) ** 2, axis=1)
    for _ in range(k - 1):
        candidate = int(np.argmax(dist * weights))
        chosen.append(candidate)
        dist = np.minimum(dist, np.sum((labs - labs[candidate]) ** 2, axis=1))
    return labs[chosen]


def _kmeans(labs: _Floats, weights: _Floats, k: int) -> _Floats:
    centers = _seed_centers(labs, weights, k)
    labels: NDArray[np.intp] | None = None
    for _ in range(_MAX_ITERATIONS):
        new_labels = nearest(labs, centers)
        if labels is not None and np.array_equal(labels, new_labels):
            break
        labels = new_labels
        totals = np.bincount(labels, weights=weights, minlength=len(centers))
        sums = np.stack(
            [
                np.bincount(labels, weights=weights * labs[:, c], minlength=len(centers))
                for c in range(3)
            ],
            axis=1,
        )
        keep = totals > 0
        centers = sums[keep] / totals[keep, None]
    return centers


def kmeans_centers(labs: _Floats, weights: _Floats, k: int) -> _Floats:
    """Deterministic weighted k-means of OKLab colors (farthest-point seeding).

    Args:
        labs: ``(n, 3)`` OKLab colors.
        weights: ``(n,)`` weight of each color (e.g. its pixel count).
        k: Wanted centers (empty clusters are dropped, so there may be fewer).

    Returns:
        ``(m, 3)`` centers, ``m <= k``.
    """
    return _kmeans(labs, weights, k)


def _group_by_hue(labs: _Floats, weights: _Floats) -> list[list[int]]:
    """Split colors into ramps: one group of greys, chromatic colors split at hue gaps."""
    chroma = np.hypot(labs[:, 1], labs[:, 2])
    hue = np.arctan2(labs[:, 2], labs[:, 1]) % math.tau
    greys = [int(i) for i in np.flatnonzero(chroma < ACHROMATIC_CHROMA)]
    chromatic = sorted(np.flatnonzero(chroma >= ACHROMATIC_CHROMA).tolist(), key=lambda i: hue[i])
    groups: list[list[int]] = [greys] if greys else []
    if chromatic:
        hues = hue[chromatic]
        gaps = np.diff(np.append(hues, hues[0] + math.tau))
        start = (int(np.argmax(gaps)) + 1) % len(chromatic)
        ordered = chromatic[start:] + chromatic[:start]
        group = [ordered[0]]
        for prev, cur in itertools.pairwise(ordered):
            gap = (hue[cur] - hue[prev]) % math.tau
            if gap > HUE_GAP:
                groups.append(group)
                group = []
            group.append(cur)
        groups.append(group)
    for group in groups:
        group.sort(key=lambda i: (labs[i, 0], i))
    groups.sort(key=lambda g: (-float(weights[g].sum()), float(labs[g[0], 0])))
    return groups


def extract_palette(
    img: RGBAImage, max_colors: int, ignore_alpha_below: int = ALPHA_THRESHOLD
) -> Palette:
    """Extract up to ``max_colors`` representative colors, grouped into dark-to-light ramps.

    Args:
        img: RGBA image ``(H, W, 4)``.
        max_colors: Maximum number of colors (>= 1).
        ignore_alpha_below: Pixels with lower alpha count as transparent and are ignored.

    Returns:
        A palette with one ramp per hue family (greys form their own ramp), each sorted by
        OKLab lightness; ramps with more pixels come first.

    Raises:
        ValueError: If ``max_colors < 1``.
        ReferenceImageError: If the image has no opaque pixels.
    """
    if max_colors < 1:
        msg = f"max_colors must be >= 1, got {max_colors}"
        raise ValueError(msg)
    pixels = img[img[..., 3] >= ignore_alpha_below][:, :3]
    if pixels.size == 0:
        msg = (
            f"the image has no opaque pixels (alpha >= {ignore_alpha_below}): check "
            "reference.background or use an image with visible content"
        )
        raise ReferenceImageError(msg)
    uniques, counts = np.unique(pixels, axis=0, return_counts=True)
    weights = counts.astype(np.float64)
    labs = srgb_to_oklab(uniques).astype(np.float64)
    if len(uniques) <= max_colors:
        rgb = uniques
    else:
        centers = _kmeans(labs, weights, max_colors)
        rgb = np.rint(oklab_to_srgb(centers) * _CHANNEL_MAX).astype(np.uint8)
        rgb = np.unique(rgb, axis=0)
        weights = np.bincount(
            nearest(labs, srgb_to_oklab(rgb).astype(np.float64)),
            weights=weights,
            minlength=len(rgb),
        )
    final_labs = srgb_to_oklab(rgb).astype(np.float64)
    colors = [Color.from_rgba(*(int(v) for v in px)) for px in rgb]
    ramps: list[Ramp] = [
        tuple(colors[i] for i in group) for group in _group_by_hue(final_labs, weights)
    ]
    return Palette(ramps=tuple(ramps))
