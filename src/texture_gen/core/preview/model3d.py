"""Draw an entity model with its texture in 3D, for the preview (SPEC-020).

Orthographic projection with a z-buffer: every face is sampled densely (several points per
texel), each point is turned and projected, and the closest point wins each pixel. Faces are
lit as in the game: top 1.0, front and back 0.8, sides 0.6, bottom 0.5. Transparent texels are
skipped, so the holes of an overlay show what is under them; see-through ones are mixed with
what is behind (SPEC-027).
"""

import math
from collections.abc import Mapping

import numpy as np
from numpy.typing import NDArray

from texture_gen.core.model.geometry import euler_matrix
from texture_gen.core.model.link import posed
from texture_gen.core.model.uv import face_rects, face_uv
from texture_gen.core.preview.sheet import Panel
from texture_gen.domain.model import CubeFace, CubeSpec, FaceUV, ModelSpec, PartSpec
from texture_gen.domain.types import RGBAImage

type Points = NDArray[np.float64]

FACE_LIGHT: dict[CubeFace, float] = {
    CubeFace.TOP: 1.0,
    CubeFace.FRONT: 0.8,
    CubeFace.BACK: 0.8,
    CubeFace.LEFT: 0.6,
    CubeFace.RIGHT: 0.6,
    CubeFace.BOTTOM: 0.5,
}
VIEWS: tuple[tuple[str, float, float], ...] = (
    ("FRONT", 0.0, 0.0),
    ("RIGHT", 90.0, 0.0),
    ("BACK", 180.0, 0.0),
    ("3/4", 35.0, 25.0),
)
"""``(label, yaw, pitch)`` of the preview views; ``RIGHT`` shows the mob's right side."""
VIEW_HEIGHT = 160
"""About how large (in pixels) the model's largest side is drawn in the preview."""
_MARGIN = 2
_OPAQUE = 255


def _face_points(cube: CubeSpec, face: CubeFace, s: Points, t: Points) -> Points:
    """3D points of face-local texture coordinates ``(s, t)`` (texel units, ``t`` down)."""
    w, h, d = cube.size
    grow = cube.inflate
    x0, y0, z0 = (c - grow for c in cube.origin)
    x1, y1, z1 = cube.origin[0] + w + grow, cube.origin[1] + h + grow, cube.origin[2] + d + grow
    sx = (x1 - x0) / (w or 1)
    sy = (y1 - y0) / (h or 1)
    sz = (z1 - z0) / (d or 1)
    match face:
        case CubeFace.FRONT:
            pts = (x1 - s * sx, y1 - t * sy, np.full_like(s, z0))
        case CubeFace.BACK:
            pts = (x0 + s * sx, y1 - t * sy, np.full_like(s, z1))
        case CubeFace.RIGHT:
            pts = (np.full_like(s, x1), y1 - t * sy, z1 - s * sz)
        case CubeFace.LEFT:
            pts = (np.full_like(s, x0), y1 - t * sy, z0 + s * sz)
        case CubeFace.TOP:
            pts = (x1 - s * sx, np.full_like(s, y1), z1 - t * sz)
        case CubeFace.BOTTOM:
            pts = (x1 - s * sx, np.full_like(s, y0), z1 - t * sz)
    x, y, z = pts
    if cube.mirror:
        x = x0 + x1 - x
    return np.stack([x, y, z], axis=-1)


def lit(texels: NDArray[np.uint8], light: float) -> NDArray[np.uint8]:
    """RGBA texels in a light from 0 to 1; the alpha stays."""
    out = texels.copy()
    out[:, :3] = np.rint(texels[:, :3] * light).astype(np.uint8)
    return out


def _face_size(cube: CubeSpec, face: CubeFace) -> tuple[float, float]:
    w, h, d = cube.size
    if face in (CubeFace.TOP, CubeFace.BOTTOM):
        return w, d
    return (d if face in (CubeFace.LEFT, CubeFace.RIGHT) else w), h


def _piece_samples(
    atlas: RGBAImage, cube: CubeSpec, face: CubeFace, piece: FaceUV, density: int
) -> tuple[Points, NDArray[np.uint8]]:
    """Points and texels of a face that shows its own piece of the atlas (SPEC-030)."""
    height, width = atlas.shape[:2]
    across, down = _face_size(cube, face)
    if across == 0 or down == 0:
        return np.zeros((0, 3)), np.zeros((0, 4), dtype=np.uint8)
    u0, v0, u1, v1 = piece.uv
    columns = math.ceil(max(across, 1.0) * density)
    rows = math.ceil(max(down, 1.0) * density)
    a, b = np.meshgrid((np.arange(columns) + 0.5) / columns, (np.arange(rows) + 0.5) / rows)
    pts = _face_points(
        cube.model_copy(update={"mirror": False}), face, a.ravel() * across, b.ravel() * down
    )
    # From the corner the points start at to the one where Blockbench starts the piece.
    if face in (CubeFace.TOP, CubeFace.BOTTOM):
        a = 1.0 - a
    if face is CubeFace.TOP:
        b = 1.0 - b
    for _ in range(piece.rotation // 90):
        a, b = b, 1.0 - a
    cols = np.clip(np.floor(u0 + a * (u1 - u0)).astype(int), 0, width - 1)
    lines = np.clip(np.floor(v0 + b * (v1 - v0)).astype(int), 0, height - 1)
    texels = atlas[lines, cols].reshape(-1, 4)
    keep = texels[:, 3] > 0
    return pts[keep], texels[keep]


def _part_samples(
    atlas: RGBAImage, part: PartSpec, density: int, light: Mapping[CubeFace, float]
) -> tuple[Points, NDArray[np.uint8]]:
    """Points and lit colors of every visible texel sample of one part."""
    points, colors = [], []
    height, width = atlas.shape[:2]
    for cube in part.cubes:
        if cube.faces is not None or cube.uv_size != cube.size:
            for face, piece in face_uv(cube).items():
                pts, texels = _piece_samples(atlas, cube, face, piece, density)
                points.append(pts)
                colors.append(lit(texels, light[face]))
            continue
        # Rects as laid out without mirror; _face_points then reflects x for mirrored boxes.
        plain = cube.model_copy(update={"mirror": False})
        for face, (u, v, w, h) in face_rects(plain).items():
            if w <= 0 or h <= 0:
                continue
            steps_s = (np.arange(w * density) + 0.5) / density
            steps_t = (np.arange(h * density) + 0.5) / density
            s, t = np.meshgrid(steps_s, steps_t)
            cols = np.clip(u + np.floor(s).astype(int), 0, width - 1)
            rows = np.clip(v + np.floor(t).astype(int), 0, height - 1)
            texels = atlas[rows, cols].reshape(-1, 4)
            keep = texels[:, 3] > 0
            pts = _face_points(cube, face, s.ravel(), t.ravel())[keep]
            points.append(pts)
            colors.append(lit(texels[keep], light[face]))
    if not points:
        return np.zeros((0, 3)), np.zeros((0, 4), dtype=np.uint8)
    pts = np.concatenate(points)
    pivot = np.array(part.pivot)
    pts = (pts - pivot) @ euler_matrix(part.rotation).T + pivot
    return pts, np.concatenate(colors)


def render_model(
    atlas: RGBAImage, model: ModelSpec, yaw: float, pitch: float, scale: int
) -> RGBAImage:
    """Draw ``model`` painted with ``atlas``.

    Args:
        atlas: The entity texture, ``(texture_height, texture_width, 4)``.
        model: The model.
        yaw: Turn around the vertical axis, degrees (0: facing the viewer; 90: its right side).
        pitch: Tilt towards the viewer, degrees (positive: seen from above).
        scale: Screen pixels per model unit.

    Returns:
        An RGBA image, transparent around the model; the same inputs give the same pixels.
    """
    return draw_points(*model_samples(atlas, model, sample_density(scale)), yaw, pitch, scale)


def sample_density(scale: float) -> int:
    """Samples per model unit that leave no holes at ``scale`` screen pixels per unit."""
    return math.ceil(scale * 1.5) + 1


def model_samples(
    atlas: RGBAImage,
    model: ModelSpec,
    density: int,
    light: Mapping[CubeFace, float] = FACE_LIGHT,
) -> tuple[Points, NDArray[np.uint8]]:
    """Points and lit colors of every visible texel sample of ``model``."""
    samples = [_part_samples(atlas, part, density, light) for part in posed(model).parts]
    return np.concatenate([p for p, _ in samples]), np.concatenate([c for _, c in samples])


def draw_points(
    pts: Points, colors: NDArray[np.uint8], yaw: float, pitch: float, scale: int
) -> RGBAImage:
    """Turn colored points and draw them in orthographic projection (see :func:`render_model`)."""
    if len(pts) == 0:
        return np.zeros((1, 1, 4), dtype=np.uint8)
    yr, pr = math.radians(yaw), math.radians(pitch)
    view = np.array([[math.cos(yr), 0, math.sin(yr)], [0, 1, 0], [-math.sin(yr), 0, math.cos(yr)]])
    tilt = np.array([[1, 0, 0], [0, math.cos(pr), math.sin(pr)], [0, -math.sin(pr), math.cos(pr)]])
    turned = pts @ (tilt @ view).T
    screen_x = -turned[:, 0] * scale
    screen_y = -turned[:, 1] * scale
    depth = turned[:, 2]
    left, top = math.floor(screen_x.min()) - _MARGIN, math.floor(screen_y.min()) - _MARGIN
    cols = np.floor(screen_x - left).astype(np.int64)
    rows = np.floor(screen_y - top).astype(np.int64)
    width, height = int(cols.max()) + 1 + _MARGIN, int(rows.max()) + 1 + _MARGIN
    out = np.zeros((height, width, 4), dtype=np.uint8)
    paint_nearest(out, rows, cols, depth, colors)
    return out


def paint_nearest(
    out: RGBAImage,
    rows: NDArray[np.int64],
    cols: NDArray[np.int64],
    depth: Points,
    colors: NDArray[np.uint8],
) -> None:
    """Paint RGBA points on ``out`` (in place): the closest solid one wins each pixel.

    The closest see-through point in front of it is then mixed over it (only one: what is
    behind it is already hidden enough for a preview).
    """
    solid = colors[:, 3] == _OPAQUE
    behind = np.full(out.shape[:2], np.inf)
    chosen = _nearest(np.flatnonzero(solid), rows, cols, depth, out.shape[1])
    out[rows[chosen], cols[chosen]] = colors[chosen]
    behind[rows[chosen], cols[chosen]] = depth[chosen]
    if solid.all():
        return
    glass = _nearest(np.flatnonzero(~solid), rows, cols, depth, out.shape[1])
    glass = glass[depth[glass] < behind[rows[glass], cols[glass]]]
    at = rows[glass], cols[glass]
    out[at] = _mixed(colors[glass], out[at])


def _nearest(
    among: NDArray[np.intp],
    rows: NDArray[np.int64],
    cols: NDArray[np.int64],
    depth: Points,
    width: int,
) -> NDArray[np.intp]:
    """Index of the closest point of each pixel, among some of the points (ties: the first)."""
    order = among[np.lexsort((among, depth[among]))]
    _, first = np.unique(rows[order] * width + cols[order], return_index=True)
    return np.asarray(order[first])


def _mixed(top: NDArray[np.uint8], below: NDArray[np.uint8]) -> NDArray[np.uint8]:
    """See-through RGBA colors over others (which may be transparent themselves)."""
    a, b = top[:, 3:] / _OPAQUE, below[:, 3:] / _OPAQUE
    alpha = a + b * (1 - a)
    rgb = (top[:, :3] * a + below[:, :3] * b * (1 - a)) / alpha
    return np.rint(np.concatenate([rgb, alpha * _OPAQUE], axis=1)).astype(np.uint8)


def model_scale(model: ModelSpec, target: int = VIEW_HEIGHT) -> int:
    """Screen pixels per unit so that the model's largest side is about ``target`` pixels."""
    cubes = [c for p in model.parts for c in p.cubes]
    spans = [
        max(c.origin[axis] + c.size[axis] + c.inflate for c in cubes)
        - min(c.origin[axis] - c.inflate for c in cubes)
        for axis in range(3)
    ]
    return max(1, int(target // max(*spans, 1.0)))


def model_views(atlas: RGBAImage, model: ModelSpec) -> list[Panel]:
    """The preview row ``FRONT | RIGHT | BACK | 3/4`` of a painted model."""
    scale = model_scale(model)
    return [
        Panel(label, render_model(atlas, model, yaw, pitch, scale)) for label, yaw, pitch in VIEWS
    ]
