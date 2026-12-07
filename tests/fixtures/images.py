"""Small synthetic RGBA images for the preprocessing, I/O and downscale tests."""

import numpy as np

from texture_gen.domain.types import RGBAImage

WHITE = (255, 255, 255)
RED = (200, 30, 40)


def solid(height: int, width: int, rgb: tuple[int, int, int], alpha: int = 255) -> RGBAImage:
    img = np.empty((height, width, 4), dtype=np.uint8)
    img[..., :3] = rgb
    img[..., 3] = alpha
    return img


def circle_mask(size: int, radius: float) -> np.ndarray:
    """Boolean mask of a disc centered in a square canvas of side ``size`` (pixel centers)."""
    yy, xx = np.mgrid[0:size, 0:size]
    center = (size - 1) / 2.0
    return np.hypot(yy - center, xx - center) <= radius


def distance_from_center(size: int) -> np.ndarray:
    yy, xx = np.mgrid[0:size, 0:size]
    center = (size - 1) / 2.0
    return np.hypot(yy - center, xx - center)


def red_circle_on_white(size: int = 64, radius: float = 20.0, noise: int = 0) -> RGBAImage:
    """Opaque image: white background (optionally noisy) and a red disc in the middle."""
    img = solid(size, size, WHITE)
    if noise:
        rng = np.random.default_rng(0)
        jitter = rng.integers(-noise, 1, size=(size, size, 3))
        img[..., :3] = np.clip(img[..., :3].astype(np.int16) + jitter, 0, 255).astype(np.uint8)
    img[circle_mask(size, radius), :3] = RED
    return img


def object_on_canvas(
    canvas: int = 512, width: int = 100, height: int = 40, top: int = 37, left: int = 201
) -> RGBAImage:
    """Transparent canvas with an opaque red rectangle of ``width`` by ``height``."""
    img = np.zeros((canvas, canvas, 4), dtype=np.uint8)
    img[top : top + height, left : left + width] = (*RED, 255)
    return img


# --------------------------------------------------------------------------- synthetic sword

type Point = tuple[float, float]

OUTLINE = (38, 34, 48)
STEEL = (168, 176, 190)
STEEL_LIGHT = (226, 230, 238)
GOLD = (204, 152, 52)
LEATHER = (112, 70, 40)


def _segment_distance(yy: np.ndarray, xx: np.ndarray, p0: Point, p1: Point) -> np.ndarray:
    (y0, x0), (y1, x1) = p0, p1
    dy, dx = y1 - y0, x1 - x0
    length2 = dy * dy + dx * dx
    if length2 == 0:  # a point
        return np.hypot(yy - y0, xx - x0)
    t = np.clip(((yy - y0) * dy + (xx - x0) * dx) / length2, 0.0, 1.0)
    return np.hypot(yy - (y0 + t * dy), xx - (x0 + t * dx))


def _paint(img: RGBAImage, dist: np.ndarray, radius: float, rgb: tuple[int, int, int]) -> None:
    """Paint a shape with an antialiased (1 px) edge: color where covered, alpha = max coverage."""
    coverage = np.clip(radius - dist + 0.5, 0.0, 1.0)
    img[coverage > 0, :3] = rgb
    img[..., 3] = np.maximum(img[..., 3], np.rint(coverage * 255).astype(np.uint8))


def synthetic_sword(size: int = 1024) -> RGBAImage:
    """A sword drawn like an AI reference: diagonal blade, guard, grip, pommel, dark outline.

    Tip at the top right, pommel at the bottom left, antialiased edges on a transparent canvas.
    """
    s = size / 1024.0
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float64)
    img = np.zeros((size, size, 4), dtype=np.uint8)

    def seg(p0: Point, p1: Point) -> np.ndarray:
        return _segment_distance(yy, xx, (p0[0] * s, p0[1] * s), (p1[0] * s, p1[1] * s))

    grip = seg((690, 334), (850, 174))
    _paint(img, grip, 34 * s, OUTLINE)
    _paint(img, grip, 20 * s, LEATHER)
    pommel = seg((890, 134), (890, 134))
    _paint(img, pommel, 46 * s, OUTLINE)
    _paint(img, pommel, 30 * s, GOLD)
    blade = seg((110, 914), (640, 384))
    _paint(img, blade, 60 * s, OUTLINE)
    _paint(img, blade, 44 * s, STEEL)
    _paint(img, seg((96, 900), (626, 370)), 14 * s, STEEL_LIGHT)
    guard = seg((560, 264), (760, 464))
    _paint(img, guard, 40 * s, OUTLINE)
    _paint(img, guard, 26 * s, GOLD)
    img[img[..., 3] == 0, :3] = 0
    return img


def diagonal_line(size: int = 1024, width: float = 64.0, offset: float = 0.0) -> RGBAImage:
    """Opaque band of perpendicular ``width`` along the main diagonal, shifted by ``offset`` px."""
    yy, xx = np.mgrid[0:size, 0:size]
    inside = np.abs(yy - xx - offset) / np.sqrt(2.0) <= width / 2.0
    img = np.zeros((size, size, 4), dtype=np.uint8)
    img[inside] = (*OUTLINE, 255)
    return img


# --------------------------------------------------------------------------- post-processing


def rgba_of(hex_color: str) -> tuple[int, int, int, int]:
    value = hex_color.lstrip("#")
    return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16), 255


def gem_item(ramp: tuple[str, ...], size: int = 16, orphans: int = 6, seed: int = 3) -> RGBAImage:
    """A 16 px rhombus gem in the colors of ``ramp`` (dark to light), with a few orphan pixels.

    Body uses the middle tone, the upper-left facet the next lighter one; ``orphans`` random body
    pixels get the darkest tone, as a downscale would leave behind.
    """
    yy, xx = np.indices((size, size))
    center = (size - 1) / 2.0
    body = np.abs(xx - center) + np.abs(yy - center) <= size / 2.0 - 1
    facet = body & (xx + yy < size - 2) & (np.abs(xx - yy) < size / 3.0)
    img = np.zeros((size, size, 4), dtype=np.uint8)
    middle = len(ramp) // 2
    img[body] = rgba_of(ramp[middle])
    img[facet] = rgba_of(ramp[min(middle + 1, len(ramp) - 1)])
    rng = np.random.default_rng(seed)
    candidates = np.argwhere(body & ~facet)
    for y, x in candidates[rng.choice(len(candidates), size=orphans, replace=False)]:
        img[y, x] = rgba_of(ramp[0])
    return img


def smooth_noise_block(ramp: tuple[str, ...], size: int = 16, seed: int = 0) -> RGBAImage:
    """Opaque, smooth but NOT periodic noise in the colors of ``ramp``: it has visible seams."""
    rng = np.random.default_rng(seed)
    coarse = rng.random((5, 5))
    grid = np.linspace(0, 4, size)
    y0 = np.minimum(np.floor(grid).astype(int), 3)
    ty = grid - y0
    rows = coarse[y0] * (1 - ty)[:, None] + coarse[y0 + 1] * ty[:, None]
    values = rows[:, y0] * (1 - ty)[None, :] + rows[:, y0 + 1] * ty[None, :]
    levels = np.minimum((values * len(ramp)).astype(int), len(ramp) - 1)
    img = np.zeros((size, size, 4), dtype=np.uint8)
    for level, hex_color in enumerate(ramp):
        img[levels == level] = rgba_of(hex_color)
    return img


def periodic_noise_block(
    ramp: tuple[str, ...], size: int = 16, seed: int = 0, cells: int = 4
) -> RGBAImage:
    """Opaque smooth noise in the colors of ``ramp`` that tiles: the coarse grid wraps around."""
    rng = np.random.default_rng(seed)
    coarse = rng.random((cells, cells))
    t = np.arange(size) * cells / size
    i0 = np.floor(t).astype(int) % cells
    i1 = (i0 + 1) % cells
    f = t - np.floor(t)
    rows = coarse[i0] * (1 - f)[:, None] + coarse[i1] * f[:, None]
    values = rows[:, i0] * (1 - f)[None, :] + rows[:, i1] * f[None, :]
    levels = np.minimum((values * len(ramp)).astype(int), len(ramp) - 1)
    img = np.zeros((size, size, 4), dtype=np.uint8)
    for level, hex_color in enumerate(ramp):
        img[levels == level] = rgba_of(hex_color)
    return img
