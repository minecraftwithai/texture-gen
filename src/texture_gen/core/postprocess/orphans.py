"""Isolated pixel cleanup (orphans) and 1 px holes."""

from collections import Counter
from collections.abc import Iterator

import numpy as np

from texture_gen.core.color.quantize import ALPHA_THRESHOLD
from texture_gen.domain.types import RGBAImage

type Pixel = tuple[int, int]
type RGBA = tuple[int, int, int, int]

_DIRECTIONS = ((-1, 0), (0, -1), (0, 1), (1, 0))  # up, left, right, down: tie-break order
_OPAQUE = 255


def _neighbors(y: int, x: int, shape: tuple[int, int], wrap: bool) -> Iterator[Pixel]:
    height, width = shape
    for dy, dx in _DIRECTIONS:
        ny, nx = y + dy, x + dx
        if wrap:
            yield ny % height, nx % width
        elif 0 <= ny < height and 0 <= nx < width:
            yield ny, nx


def _majority(colors: list[RGBA]) -> RGBA:
    """Most frequent color; ties go to the one seen first."""
    counts = Counter(colors)
    return max(counts, key=lambda c: (counts[c], -colors.index(c)))


def _fix_alpha(img: RGBAImage, wrap: bool) -> None:
    """Drop opaque pixels without opaque neighbors; fill transparent pixels enclosed by 4 opaque."""
    shape = (img.shape[0], img.shape[1])
    opaque = img[..., 3] == _OPAQUE
    lonely = [
        (y, x)
        for y, x in map(tuple, np.argwhere(opaque))
        if not any(opaque[n] for n in _neighbors(y, x, shape, wrap))
    ]
    for pixel in lonely:
        img[pixel] = 0
        opaque[pixel] = False
    for y, x in map(tuple, np.argwhere(~opaque)):
        around = list(_neighbors(y, x, shape, wrap))
        if len(around) == len(_DIRECTIONS) and all(opaque[n] for n in around):
            img[y, x] = _majority([_rgba(img, n) for n in around])


def _rgba(img: RGBAImage, pixel: Pixel) -> RGBA:
    r, g, b, a = (int(v) for v in img[pixel])
    return r, g, b, a


def _component(img: RGBAImage, start: Pixel, wrap: bool) -> list[Pixel]:
    """Pixels 4-connected to ``start`` with exactly its color."""
    color = _rgba(img, start)
    shape = (img.shape[0], img.shape[1])
    seen, stack = {start}, [start]
    while stack:
        y, x = stack.pop()
        for n in _neighbors(y, x, shape, wrap):
            if n not in seen and _rgba(img, n) == color:
                seen.add(n)
                stack.append(n)
    return sorted(seen)


def _recolor_small_components(img: RGBAImage, min_size: int, wrap: bool) -> bool:
    shape = (img.shape[0], img.shape[1])
    changed = False
    visited: set[Pixel] = set()
    for start in map(tuple, np.argwhere(img[..., 3] == _OPAQUE)):
        if start in visited:
            continue
        component = _component(img, start, wrap)
        visited.update(component)
        if len(component) > min_size:
            continue
        members = set(component)
        around = [
            _rgba(img, n)
            for y, x in component
            for n in _neighbors(y, x, shape, wrap)
            if n not in members and img[n][3] == _OPAQUE
        ]
        if around:
            color = _majority(around)
            for pixel in component:
                img[pixel] = color
            changed = True
    return changed


def remove_orphans(img: RGBAImage, min_size: int = 1, wrap: bool = False) -> RGBAImage:
    """Recolor isolated pixels with the majority color of their neighbors.

    Alpha first: an opaque pixel with no opaque 4-neighbor becomes transparent, and a transparent
    pixel enclosed by 4 opaque ones takes their majority color. Then every 4-connected region of
    one color with at most ``min_size`` pixels takes the majority color of its opaque neighbors
    (ties: up, left, right, down). Repeats until nothing changes, so it is idempotent.

    Args:
        img: RGBA image ``(H, W, 4)``; alpha is binarized at 128.
        min_size: Largest region size that counts as orphan.
        wrap: Treat opposite borders as neighbors (seamless blocks).

    Returns:
        A new image with binary alpha.
    """
    out = img.copy()
    opaque = out[..., 3] >= ALPHA_THRESHOLD
    out[~opaque] = 0
    out[opaque, 3] = _OPAQUE
    _fix_alpha(out, wrap)
    while _recolor_small_components(out, min_size, wrap):
        pass
    return out
