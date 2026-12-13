"""Isometric block preview: three faces in 2:1 pixel-art projection, shaded like the game."""

from collections.abc import Callable

import numpy as np
from numpy.typing import NDArray

from texture_gen.core.preview.canvas import SHEET_BG, canvas, check_positive, check_rgba, over
from texture_gen.domain.types import RGBAImage
from texture_gen.errors import GenerationError

TOP_SHADE = 1.0
LEFT_SHADE = 0.8
RIGHT_SHADE = 0.6

type Coords = NDArray[np.float64]
type FaceMap = Callable[[Coords, Coords], tuple[Coords, Coords]]


def _check_faces(faces: tuple[RGBAImage, ...]) -> int:
    for face in faces:
        check_rgba(face, "cube face")
        if face.shape[0] != face.shape[1]:
            msg = f"cube faces must be square, got {face.shape[1]}x{face.shape[0]}"
            raise GenerationError(msg)
    sizes = sorted({face.shape[0] for face in faces})
    if len(sizes) > 1:
        msg = f"cube faces must all have the same size, got {sizes}"
        raise GenerationError(msg)
    return int(sizes[0])


def _face_maps(n: int, s: int) -> tuple[FaceMap, FaceMap, FaceMap]:
    """Inverse maps from pixel centers ``(x, y)`` to face texel coordinates ``(u, v)``.

    One texel step: texture x goes ``(±2s, +s)`` on screen, texture y goes ``(-2s, +s)`` on the
    top face and ``(0, +2s)`` on the sides. The top vertex is at ``(2ns, 0)``.
    """

    def top(x: Coords, y: Coords) -> tuple[Coords, Coords]:
        a, b = (x - 2 * n * s) / (2 * s), y / s  # a = u - v, b = u + v
        return (a + b) / 2, (b - a) / 2

    def left(x: Coords, y: Coords) -> tuple[Coords, Coords]:
        u = x / (2 * s)
        return u, (y - n * s - s * u) / (2 * s)

    def right(x: Coords, y: Coords) -> tuple[Coords, Coords]:
        u = (x - 2 * n * s) / (2 * s)
        return u, (y - 2 * n * s + s * u) / (2 * s)

    return top, left, right


def iso_cube(
    top: RGBAImage, side: RGBAImage, front: RGBAImage | None = None, *, scale: int = 1
) -> RGBAImage:
    """Draw a block as an isometric cube (affine inverse mapping + nearest, no antialiasing).

    Faces are shaded as in the game, multiplying sRGB: top x1.0, left x0.8, right x0.6. This is
    display only; the textures do not change.

    Args:
        top: Top face, square RGBA.
        side: Right face (and the left one when ``front`` is ``None``).
        front: Left face.
        scale: Screen pixels per half texel; the cube is ``4·N·scale`` px wide and tall.

    Returns:
        An opaque image ``(4·N·scale, 4·N·scale, 4)``, sheet background around the cube.

    Raises:
        GenerationError: If a face is not square RGBA, sizes differ or ``scale < 1``.
    """
    left_face = side if front is None else front
    n = _check_faces((top, side, left_face))
    check_positive(scale, "scale")
    size = 4 * n * scale
    out = canvas(size, size, SHEET_BG)
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float64) + 0.5
    maps = _face_maps(n, scale)
    for face, shade, face_map in zip(
        (top, left_face, side), (TOP_SHADE, LEFT_SHADE, RIGHT_SHADE), maps, strict=True
    ):
        u, v = face_map(xx, yy)
        inside = (u >= 0) & (u < n) & (v >= 0) & (v < n)
        texels = face[np.floor(v[inside]).astype(int), np.floor(u[inside]).astype(int)]
        shaded = texels.copy()
        shaded[:, :3] = np.clip(np.rint(texels[:, :3] * shade), 0, 255).astype(np.uint8)
        out[inside, :3] = over(shaded[None], np.array(SHEET_BG))[0]
    return out
