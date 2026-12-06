"""Small synthetic RGBA images for the preprocessing and I/O tests."""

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
