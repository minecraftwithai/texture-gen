"""``ore``: a base texture with organic, shaded clusters in the accent ramp."""

import math

import numpy as np
from numpy.typing import NDArray

from texture_gen.core.generators.common import REFERENCE_SIZE, params_as, ramp_rgb
from texture_gen.core.generators.registry import pick_ramp, register_generator, run_generator
from texture_gen.domain.base import DomainModel
from texture_gen.domain.color import Palette
from texture_gen.domain.generators import OreParams
from texture_gen.domain.types import RGBAImage
from texture_gen.errors import SpecError

MAX_ATTEMPTS = 50
"""Seeds tried per cluster before giving up on it (no free spot left)."""

type Mask = NDArray[np.bool_]
type Labels = NDArray[np.intp]


def _grow4(mask: Mask) -> Mask:
    """Pixels 4-adjacent to ``mask`` (wrapping)."""
    return np.roll(mask, 1, 0) | np.roll(mask, -1, 0) | np.roll(mask, 1, 1) | np.roll(mask, -1, 1)


def _neighbors4(mask: Mask) -> NDArray[np.float64]:
    """How many 4-neighbors of each pixel are in ``mask`` (wrapping)."""
    m = mask.astype(np.float64)
    return np.roll(m, 1, 0) + np.roll(m, -1, 0) + np.roll(m, 1, 1) + np.roll(m, -1, 1)


def _dilate8(mask: Mask) -> Mask:
    """``mask`` plus its 8 neighbors (wrapping)."""
    rows = mask | np.roll(mask, 1, 0) | np.roll(mask, -1, 0)
    return rows | np.roll(rows, 1, 1) | np.roll(rows, -1, 1)


def grow_clusters(
    size: int, count: int, diameters: tuple[int, int], rng: np.random.Generator
) -> Labels:
    """Grow ``count`` organic clusters on a torus; they never touch, not even diagonally.

    Each cluster starts at a random free pixel and adds free 4-neighbors until it has
    ``round(pi/4 * d^2)`` pixels, with ``d`` drawn from ``diameters`` (given for 16 px and scaled
    to ``size``). A candidate is drawn with weight (its neighbors in the cluster)², so clusters
    stay compact blobs instead of thin branches.

    Returns:
        ``(size, size)`` labels: 0 for none, ``1..count`` per cluster (a cluster that found no
        room after :data:`MAX_ATTEMPTS` seeds is skipped).
    """
    labels = np.zeros((size, size), dtype=np.intp)
    scale = size / REFERENCE_SIZE
    low, high = diameters
    for cluster in range(1, count + 1):
        diameter = int(rng.integers(low, high + 1)) * scale
        target = max(1, round(math.pi / 4 * diameter * diameter))
        blocked = _dilate8(labels > 0)
        for _ in range(MAX_ATTEMPTS):
            y, x = (int(v) for v in rng.integers(0, size, 2))
            if blocked[y, x]:
                continue
            labels[y, x] = cluster
            for _grown in range(1, target):
                mask = labels == cluster
                free = np.flatnonzero(_grow4(mask) & (labels == 0) & ~blocked)
                if free.size == 0:
                    break
                weights = _neighbors4(mask).ravel()[free] ** 2
                labels.flat[rng.choice(free, p=weights / weights.sum())] = cluster
            break
    return labels


def shade_clusters(labels: Labels, steps: int) -> Labels:
    """Ramp index of each cluster pixel, lit from the top left.

    Middle tone; one up where the pixel above or to the left is outside the cluster, one down
    where the one below or to the right is; the cluster's top-left pixel gets the lightest tone.
    """
    body = steps // 2
    light, dark = min(body + 1, steps - 1), max(body - 1, 0)
    tones = np.full(labels.shape, body, dtype=np.intp)
    for cluster in np.unique(labels[labels > 0]):
        mask = labels == cluster
        lit = mask & ~(np.roll(mask, 1, 0) & np.roll(mask, 1, 1))
        shaded = mask & ~(np.roll(mask, -1, 0) & np.roll(mask, -1, 1)) & ~lit
        tones[lit], tones[shaded] = light, dark
        ys, xs = np.nonzero(lit)
        first = np.lexsort((ys, ys + xs))[0]
        tones[ys[first], xs[first]] = steps - 1
    return tones


@register_generator(
    "ore", OreParams, example={"base": "stone", "clusters": 4, "cluster_size": [2, 4]}
)
def ore(size: int, palette: Palette, params: DomainModel, rng: np.random.Generator) -> RGBAImage:
    """Ore block: a base texture (stone by default) with organic clusters of the accent color.

    The base comes from the generator ``base`` (with a child rng, so it is stable); clusters use
    ramp ``accent_ramp``, lit from the top left, with an optional 1 px drop shadow (``rim``).
    """
    p = params_as(params, OreParams)
    if p.base == "ore":
        msg = "ore.base cannot be 'ore': use a background generator such as 'stone'"
        raise SpecError(msg)
    if len(palette.ramps) < 2:  # noqa: PLR2004
        msg = (
            "generator 'ore' needs an accent ramp for the ore color: add one to palette.accents, "
            "e.g. {'base': '#3fd4c8'}"
        )
        raise SpecError(msg)
    accent = pick_ramp(palette, p.accent_ramp, "accent_ramp")
    img = run_generator(p.base, size, palette, p.base_params, rng.spawn(1)[0])
    base_ramp = pick_ramp(palette, int(p.base_params.get("ramp", 0)), "base_params.ramp")

    labels = grow_clusters(size, p.clusters, p.cluster_size, rng)
    cluster = labels > 0
    if p.rim:
        rim = (np.roll(cluster, 1, 0) | np.roll(cluster, 1, 1)) & ~cluster
        img[rim, :3] = ramp_rgb(base_ramp)[0]
    img[cluster, :3] = ramp_rgb(accent)[shade_clusters(labels, len(accent))[cluster]]
    return img
