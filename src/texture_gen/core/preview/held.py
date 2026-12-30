"""Draw an item in the player's hand, in first and third person (SPEC-024).

The game gives a flat item one pixel of thickness and places it with the ``display`` numbers of
its model; the rest of the way to the hand or to the camera is in the game's code. Both are
written here as data (Minecraft Java 26.4.1), so the preview works without the game.

Units are model pixels (16 per block). Hand points end up in the Blockbench space of
:mod:`texture_gen.domain.model`; first person uses camera space (y up, looking towards ``-z``).
"""

import math
from collections.abc import Callable
from dataclasses import dataclass
from functools import cache

import numpy as np
from numpy.typing import NDArray

from texture_gen.core.model import HeldShape, display_matrix, posed, resolve_model
from texture_gen.core.model.geometry import cube_corners
from texture_gen.core.model.uv import face_rects
from texture_gen.core.preview.canvas import check_rgba
from texture_gen.core.preview.model3d import (
    FACE_LIGHT,
    Points,
    draw_points,
    lit,
    model_samples,
    paint_nearest,
    sample_density,
)
from texture_gen.core.preview.sheet import Panel
from texture_gen.core.preview.upscale import zoom_to
from texture_gen.domain.hand import HandPose, HeldParent, ItemDisplay
from texture_gen.domain.model import CubeFace, ModelSpec, Vec3
from texture_gen.domain.types import RGBAImage

type HeldPose = HeldParent | HandPose
type Samples = tuple[Points, NDArray[np.uint8]]


def _display(rotation: Vec3, translation: Vec3, scale: float) -> ItemDisplay:
    return ItemDisplay(rotation=rotation, translation=translation, scale=scale)


_FIRST = _display((0.0, -90.0, 25.0), (1.13, 3.2, 1.13), 0.68)
FIRST_PERSON: dict[HeldParent, ItemDisplay] = {"handheld": _FIRST, "generated": _FIRST}
THIRD_PERSON: dict[HeldParent, ItemDisplay] = {
    "handheld": _display((0.0, -90.0, 55.0), (0.0, 4.0, 0.5), 0.85),
    "generated": _display((0.0, 0.0, 0.0), (0.0, 3.0, 1.0), 0.55),
}


def displays(pose: HeldPose) -> tuple[ItemDisplay, ItemDisplay]:
    """``(first person, third person)`` of a pose; a custom one falls back to its parent."""
    if isinstance(pose, HandPose):
        first = pose.firstperson or FIRST_PERSON[pose.parent]
        return first, pose.thirdperson or THIRD_PERSON[pose.parent]
    return FIRST_PERSON[pose], THIRD_PERSON[pose]


ITEM_UNITS = 16.0
"""Side of an item in model pixels, whatever its texture size."""
MAX_HELD_SIDE = 256
"""Larger item textures are reduced first: the hand is drawn smaller than that anyway."""
EDGE_LIGHT = 0.7
"""Light of the item's 1 px thick edges; the large faces keep the texture's colors."""

_ARM_PIVOT = np.array([-5.0, 2.0, 0.0])
_HAND = np.array([1.0, 2.0, -10.0])
_ARM_ANGLE = -18.0
"""Rotation of the arm that holds an item, in the game's (y down) space."""

_CAMERA_OFFSET = 16 * np.array([0.56, -0.52, -0.72])
_FOV = 70.0
_NEAR = 0.8
FIRST_PERSON_SIZE = (180, 320)
"""``(height, width)`` of the first-person panel (16:9, like the game's window)."""
SKY, GROUND, CROSSHAIR = (140, 178, 226), (106, 142, 78), (235, 235, 235)

THIRD_PERSON_SCALE = 6
ICON_SCALE = 6
"""Screen pixels per item pixel: the inventory slot of a 3D item, enlarged."""
THIRD_PERSON_VIEWS: tuple[tuple[str, float, float], ...] = (
    ("3RD SIDE", 90.0, 0.0),
    ("3RD FRONT", 35.0, 15.0),
)

_BODY_COLORS: dict[str, tuple[int, int, int]] = {
    "head": (205, 176, 148),
    "body": (112, 128, 146),
    "right_arm": (190, 160, 132),
    "right_leg": (78, 84, 104),
}
_EYES = (54, 58, 74)


def _turn(axis: int, degrees: float) -> Points:
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    i, j = [(1, 2), (2, 0), (0, 1)][axis]
    out = np.eye(3)
    out[i, i], out[i, j], out[j, i], out[j, j] = c, -s, s, c
    return out


def item_samples(img: RGBAImage, density: int) -> Samples:
    """Points and colors of the thick item: the box ``x, y`` in 0..16, ``z`` in 7.5..8.5.

    Args:
        img: The item texture (square).
        density: Samples per model pixel.
    """
    size = max(img.shape[:2])
    texel = ITEM_UNITS / size
    n = math.ceil(density * texel)
    m = density + 1
    solid = np.pad(img[..., 3] > 0, 1)
    inner = solid[1:-1, 1:-1]
    steps, across = (np.arange(n) + 0.5) / n, np.linspace(-0.5, 0.5, m)
    points: list[Points] = []
    colors: list[NDArray[np.uint8]] = []

    def add(mask: NDArray[np.bool_], s: Points, t: Points, z: Points, light: float) -> None:
        """Samples at ``(column + s, row + t, 8 + z)`` of every pixel in ``mask``."""
        rows, cols = np.nonzero(mask)
        x = (cols[:, None] + s) * texel
        y = ITEM_UNITS - (rows[:, None] + t) * texel
        points.append(np.stack([x, y, np.broadcast_to(8 + z, x.shape)], axis=-1).reshape(-1, 3))
        colors.append(np.repeat(lit(img[rows, cols], light), len(s), axis=0))

    s, t = (g.ravel() for g in np.meshgrid(steps, steps))
    for z in (-0.5, 0.5):
        add(inner, s, t, np.full_like(s, z), 1.0)
    along, depth = (g.ravel() for g in np.meshgrid(steps, across))
    low, high = np.zeros_like(along), np.ones_like(along)
    add(inner & ~solid[:-2, 1:-1], along, low, depth, EDGE_LIGHT)
    add(inner & ~solid[2:, 1:-1], along, high, depth, EDGE_LIGHT)
    add(inner & ~solid[1:-1, :-2], low, along, depth, EDGE_LIGHT)
    add(inner & ~solid[1:-1, 2:], high, along, depth, EDGE_LIGHT)
    return np.concatenate(points), np.concatenate(colors)


def _displayed(pts: Points, display: ItemDisplay) -> Points:
    """Apply a ``display`` entry around the item's center, as the game does."""
    turn = display_matrix(display.rotation)
    placed = (pts - ITEM_UNITS / 2) * display.scale @ turn.T + np.array(display.translation)
    return np.asarray(placed, dtype=np.float64)


def in_right_hand(pts: Points, pose: HeldPose) -> Points:
    """Item points placed in the right hand of the mannequin (Blockbench space)."""
    return _in_hand(pts, displays(pose)[1])


def _in_hand(pts: Points, display: ItemDisplay) -> Points:
    hand = (_displayed(pts, display) + _HAND) @ (_turn(0, -90.0) @ _turn(1, 180.0)).T
    x, y, z = (hand @ _turn(0, _ARM_ANGLE).T + _ARM_PIVOT).T
    return np.stack([-x, 24.0 - y, z], axis=-1)


@dataclass(frozen=True, eq=False)
class _Held:
    """An item in the hand, flat or 3D.

    Attributes:
        samples: Its points and colors, with so many samples per item pixel.
        corners: Points around it, to know how close to the camera it gets.
        first: Its pose in first person.
        third: Its pose in third person.
    """

    samples: Callable[[int], Samples]
    corners: Points
    first: ItemDisplay
    third: ItemDisplay


def _flat(img: RGBAImage, pose: HeldPose) -> _Held:
    first, third = displays(pose)
    corners = np.array([[x, y, 8.0] for x in (0.0, 16.0) for y in (0.0, 16.0)])
    return _Held(lambda density: item_samples(img, density), corners, first, third)


def _solid(atlas: RGBAImage, model: ModelSpec, shape: HeldShape) -> _Held:
    # Lit as the item stands in the hand, not as it lies in the model.
    light = {face: FACE_LIGHT[side] for face, side in shape.ups.items()}

    def samples(density: int) -> Samples:
        points, colors = model_samples(atlas, model, math.ceil(density * shape.zoom), light)
        return shape.place(points), colors

    boxes = [cube_corners(cube) for part in posed(model).parts for cube in part.cubes]
    return _Held(
        samples,
        shape.place(np.concatenate(boxes)),
        shape.displays["firstperson_righthand"],
        shape.displays["thirdperson_righthand"],
    )


@cache
def _mannequin() -> tuple[ModelSpec, RGBAImage]:
    """A plain player-sized figure with the right arm in the holding pose, and its atlas."""
    model = resolve_model("zombie")
    atlas = np.zeros((*model.atlas, 4), dtype=np.uint8)
    parts = []
    for part in model.parts:
        if part.overlay:
            continue
        for u, v, w, h in face_rects(part.cubes[0]).values():
            if part.name in _BODY_COLORS:
                atlas[v : v + h, u : u + w] = (*_BODY_COLORS[part.name], 255)
        # The game's y-down angle changes sign in Blockbench space.
        holding = part.name == "right_arm"
        turned = {"rotation": (-_ARM_ANGLE, 0.0, 0.0)} if holding else {}
        parts.append(part.model_copy(update=turned))
        if part.name == "head":
            u, v, _, _ = face_rects(part.cubes[0])[CubeFace.FRONT]
            atlas[v + 4, [u + 1, u + 2, u + 5, u + 6]] = (*_EYES, 255)
    return model.model_copy(update={"parts": tuple(parts)}), atlas


def third_person(img: RGBAImage, pose: HeldPose, yaw: float, pitch: float) -> RGBAImage:
    """The mannequin holding the item, as another player sees it.

    Args:
        img: The item texture.
        pose: The item model's parent.
        yaw: Turn, degrees (0: facing the viewer; 90: its right side).
        pitch: Tilt, degrees (positive: seen from above).

    Returns:
        An RGBA image, transparent around the figure.
    """
    return _third_person(_flat(img, pose), yaw, pitch)


def _third_person(held: _Held, yaw: float, pitch: float) -> RGBAImage:
    model, atlas = _mannequin()
    density = sample_density(THIRD_PERSON_SCALE)
    body, body_colors = model_samples(atlas, model, density)
    item, item_colors = held.samples(math.ceil(density * max(1.0, held.third.scale)))
    pts = np.concatenate([body, _in_hand(item, held.third)])
    colors = np.concatenate([body_colors, item_colors])
    return draw_points(pts, colors, yaw, pitch, THIRD_PERSON_SCALE)


def first_person(img: RGBAImage, pose: HeldPose) -> RGBAImage:
    """The player's own screen, standing still with the item in the right hand."""
    return _first_person(_flat(img, pose))


def _first_person(held: _Held) -> RGBAImage:
    height, width = FIRST_PERSON_SIZE
    out = np.full((height, width, 4), 255, dtype=np.uint8)
    out[: height // 2, :, :3] = SKY
    out[height // 2 :, :, :3] = GROUND
    focal = height / 2 / math.tan(math.radians(_FOV / 2))
    display = held.first
    nearest = -(_displayed(held.corners, display) + _CAMERA_OFFSET)[:, 2].max()
    density = sample_density(focal * display.scale / max(float(nearest), 2.0))
    pts, colors = held.samples(density)
    x, y, z = (_displayed(pts, display) + _CAMERA_OFFSET).T
    depth = -z
    safe = np.maximum(depth, _NEAR)
    cols = np.floor(width / 2 + focal * x / safe).astype(np.int64)
    rows = np.floor(height / 2 - focal * y / safe).astype(np.int64)
    seen = (depth > _NEAR) & (cols >= 0) & (cols < width) & (rows >= 0) & (rows < height)
    paint_nearest(out, rows[seen], cols[seen], depth[seen], colors[seen])
    cy, cx = height // 2, width // 2
    out[cy, cx - 3 : cx + 4, :3] = CROSSHAIR
    out[cy - 3 : cy + 4, cx, :3] = CROSSHAIR
    return out


def held_row(img: RGBAImage, pose: HeldPose) -> list[Panel]:
    """The preview row ``1ST PERSON | 3RD SIDE | 3RD FRONT`` of an item in the hand."""
    check_rgba(img, "item texture")
    img = zoom_to(img, MAX_HELD_SIDE).image
    return _row(_flat(img, pose))


def _row(held: _Held) -> list[Panel]:
    views = [
        Panel(label, _third_person(held, yaw, pitch)) for label, yaw, pitch in THIRD_PERSON_VIEWS
    ]
    return [Panel("1ST PERSON", _first_person(held)), *views]


def held_model_row(atlas: RGBAImage, model: ModelSpec, shape: HeldShape) -> list[Panel]:
    """The same row for a 3D item; without a flat icon, also how the inventory shows it."""
    held = _solid(atlas, model, shape)
    row = _row(held)
    if "gui" in shape.displays:
        gui = shape.displays["gui"]
        points, colors = held.samples(sample_density(ICON_SCALE * gui.scale))
        # The inventory looks from the other side of the item.
        icon = draw_points(_displayed(points, gui), colors, 180.0, 0.0, ICON_SCALE)
        row.append(Panel("INVENTORY", icon))
    return row
