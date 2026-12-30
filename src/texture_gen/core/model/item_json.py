"""A model as a Minecraft item: held in the hand, in the game's JSON format (SPEC-031).

The boxes are only moved, so that the grip falls on the center of the item (8, 8, 8), where the
game puts the hand. Pointing the tip up is part of the pose: no box is turned and no texture is
drawn again, so a model in any direction works.
"""

from dataclasses import dataclass
from typing import Any

import numpy as np

from texture_gen.core.model.bbmodel import BB_FACES
from texture_gen.core.model.geometry import (
    DECIMALS,
    Floats,
    cube_corners,
    euler_matrix,
    matrix_euler,
    part_corners,
    tidy,
)
from texture_gen.core.model.link import posed
from texture_gen.core.model.uv import face_uv
from texture_gen.domain.hand import MAX_DISPLAY_SCALE, HeldModel, ItemDisplay, Tip
from texture_gen.domain.model import CubeFace, CubeSpec, ModelSpec, PartSpec, Vec3
from texture_gen.errors import SpecError

CENTER = 8.0
"""The middle of an item, where the hand holds it."""
_REACH = 24.0
"""The game reads boxes from -16 to 32: 24 pixels to each side of the center."""
_UV_SIDE = 16.0
"""A texture is always 16 wide and 16 high in a face's ``uv``, whatever its pixels."""
_TURNS: dict[Tip, Vec3] = {
    "up": (0.0, 0.0, 0.0),
    "down": (180.0, 0.0, 0.0),
    "north": (90.0, 0.0, 0.0),
    "south": (-90.0, 0.0, 0.0),
    "east": (0.0, 0.0, 90.0),
    "west": (0.0, 0.0, -90.0),
}
"""The turn that points the tip up."""
_GRIP_HEIGHT = 2.0
"""Half a fist: how far from the base an item is held when nobody says where."""

_FULL_SCALE, _FULL_LENGTH = 0.85, 24.0
"""Scale of the game's tools in third person, and the length a longer model is reduced to."""
_FIRST_SHARE = 0.54
"""Size in first person, next to the camera, compared to third person."""
_THIRD = ((0.0, -90.0, 10.0), (0.0, -1.2, 1.2))
_FIRST = ((0.0, -90.0, -28.0), (-0.8, 0.4, -1.5))

_LONG = 1.5
"""Models this much longer than wide lean in the inventory, like swords."""
_ICON_SIDE, _GROUND_SIDE = 15.0, 8.0
_NORMALS: dict[CubeFace, Vec3] = {
    CubeFace.FRONT: (0, 0, -1),
    CubeFace.BACK: (0, 0, 1),
    CubeFace.RIGHT: (1, 0, 0),
    CubeFace.LEFT: (-1, 0, 0),
    CubeFace.TOP: (0, 1, 0),
    CubeFace.BOTTOM: (0, -1, 0),
}


@dataclass(frozen=True)
class HeldShape:
    """How the game places a model held as an item.

    Attributes:
        grip: The point of the model that goes to the center of the item.
        zoom: Size of the boxes in the file; less than 1 when the model is too long for it (the
            displays make up for it).
        displays: The ``display`` of the item model: hands and, without an icon, the rest.
        ups: The side of the standing item that each face of the model ends up on.
    """

    grip: Vec3
    zoom: float
    displays: dict[str, ItemDisplay]
    ups: dict[CubeFace, CubeFace]

    def place(self, points: Floats) -> Floats:
        """Points of the model in the coordinates of the item."""
        return np.asarray((points - np.array(self.grip)) * self.zoom + CENTER)


def display_matrix(degrees: Vec3) -> Floats:
    """The turn of a ``display`` entry: around z first, then y, then x."""
    x, y, z = degrees
    return euler_matrix((-x, -y, -z)).T


def _display_angles(turn: Floats) -> Vec3:
    x, y, z = matrix_euler(turn.T)
    return -x + 0.0, -y + 0.0, -z + 0.0


def _standing(model: ModelSpec, tip: Tip) -> Floats:
    """Every corner of the model with the tip up."""
    corners = np.concatenate([part_corners(part) for part in posed(model).parts])
    return np.asarray(corners @ euler_matrix(_TURNS[tip]).T)


def _grip(standing: Floats, tip: Tip) -> Vec3:
    """The middle of the model near its base."""
    low, high = standing.min(axis=0), standing.max(axis=0)
    point = (low + high) / 2
    point[1] = low[1] + min(_GRIP_HEIGHT, (high[1] - low[1]) / 2)
    return tidy(point @ euler_matrix(_TURNS[tip]))


def _fitted(turn: Floats, points: Floats, side: float, lift: float = 0.0) -> ItemDisplay:
    """A pose that shows the whole model, centered, ``side`` pixels large."""
    seen = points @ turn.T
    low, high = seen.min(axis=0), seen.max(axis=0)
    scale = side / max(float((high - low)[:2].max()), 1.0)
    shift = -(low + high) / 2 * scale + np.array([0.0, lift, 0.0])
    return ItemDisplay(rotation=_display_angles(turn), translation=tidy(shift), scale=scale)


def _whole_poses(around_grip: Floats, up: Floats) -> dict[str, ItemDisplay]:
    """Inventory, ground, item frame and shelf, for an item without a flat icon."""
    standing = around_grip @ up.T
    width, height, depth = np.ptp(standing, axis=0)
    long = height > _LONG * max(width, depth)
    lean = euler_matrix((0.0, 0.0, -45.0 if long else 0.0))
    back = euler_matrix((0.0, 180.0, 0.0))
    corner = euler_matrix((0.0, 225.0, 0.0)) if long else display_matrix((30.0, 225.0, 0.0))
    return {
        "gui": _fitted(lean @ corner @ up, around_grip, _ICON_SIDE),
        "ground": _fitted(up, around_grip, _GROUND_SIDE, lift=3.0),
        "fixed": _fitted(back @ lean @ up, around_grip, _ICON_SIDE),
        "on_shelf": _fitted(back @ lean @ up, around_grip, _ICON_SIDE),
    }


def hold_model(model: ModelSpec, held: HeldModel) -> HeldShape:
    """Work out where the model goes in the hand.

    Args:
        model: The model, any size and direction.
        held: Where it is held and where its tip points.

    Raises:
        SpecError: A custom pose makes a very long model larger than the game can.
    """
    up = euler_matrix(_TURNS[held.tip])
    standing = _standing(model, held.tip)
    grip = held.grip or _grip(standing, held.tip)
    model = posed(model)
    boxes = np.concatenate([cube_corners(cube) for part in model.parts for cube in part.cubes])
    reach = float(np.abs(boxes - np.array(grip)).max())
    zoom = min(1.0, _REACH / reach)
    length = float(np.ptp(standing[:, 1]))
    size = min(_FULL_SCALE, _FULL_LENGTH / max(length, 1.0))
    third = held.thirdperson or ItemDisplay(rotation=_THIRD[0], translation=_THIRD[1], scale=size)
    first = held.firstperson or ItemDisplay(
        rotation=_FIRST[0], translation=_FIRST[1], scale=size * _FIRST_SHARE
    )
    around_grip = standing @ up - np.array(grip)
    poses = {}
    flip = np.diag([-1.0, 1.0, 1.0])
    for view, pose in (("thirdperson", third), ("firstperson", first)):
        turn = display_matrix(pose.rotation)
        # The game mirrors the pose of the left hand, not the model: undo it on the tip's turn.
        for hand, own in (("righthand", up), ("lefthand", flip @ up @ flip)):
            angles = _display_angles(turn @ own)
            poses[f"{view}_{hand}"] = pose.model_copy(update={"rotation": angles})
    if held.icon is None:
        poses |= _whole_poses(around_grip, up)
    largest = max(pose.scale for pose in poses.values()) / zoom
    if largest > MAX_DISPLAY_SCALE:
        msg = (
            f"the model reaches {reach:.0f} pixels from the grip: the game cannot show it that "
            f"large; use a scale of at most {MAX_DISPLAY_SCALE * zoom:.2f}"
        )
        raise SpecError(msg)
    return HeldShape(
        grip=grip,
        zoom=zoom,
        displays={
            name: pose.model_copy(update={"scale": round(pose.scale / zoom, DECIMALS)})
            for name, pose in poses.items()
        },
        ups={face: _side(up @ np.array(normal)) for face, normal in _NORMALS.items()},
    )


def _side(normal: Floats) -> CubeFace:
    return max(_NORMALS, key=lambda face: float(np.dot(_NORMALS[face], normal)))


def _rotation(part: PartSpec, shape: HeldShape) -> dict[str, Any] | None:
    angles = dict(zip("xyz", part.rotation, strict=True))
    turned = [axis for axis, angle in angles.items() if angle]
    if not turned:
        return None
    origin = list(tidy(shape.place(np.array(part.pivot))))
    if len(turned) == 1:
        return {"origin": origin, "axis": turned[0], "angle": angles[turned[0]]}
    return {"origin": origin, **angles}


def _element(
    cube: CubeSpec, shape: HeldShape, rotation: dict[str, Any] | None, texel: tuple[float, ...]
) -> dict[str, Any]:
    corners = shape.place(cube_corners(cube))
    faces: dict[str, Any] = {}
    for face, own in face_uv(cube).items():
        uv = [round(value * scale, DECIMALS) for value, scale in zip(own.uv, texel, strict=True)]
        faces[BB_FACES[face]] = {"uv": uv, "texture": "#texture"}
        if own.rotation:
            faces[BB_FACES[face]]["rotation"] = own.rotation
    return {
        "from": list(tidy(corners.min(axis=0))),
        "to": list(tidy(corners.max(axis=0))),
        **({} if rotation is None else {"rotation": rotation}),
        "faces": faces,
    }


def model_elements(model: ModelSpec, shape: HeldShape) -> list[dict[str, Any]]:
    """The ``elements`` of a model of the game: one for each box with some face."""
    height, width = model.atlas
    texel = (_UV_SIDE / width, _UV_SIDE / height) * 2
    return [
        _element(cube, shape, _rotation(part, shape), texel)
        for part in posed(model).parts
        for cube in part.cubes
        if face_uv(cube)
    ]


def item_model(
    model: ModelSpec, shape: HeldShape, texture: str, *, shelf: bool = True
) -> dict[str, Any]:
    """The item model of the game (``models/item/<name>.json``).

    Args:
        model: The placed model.
        shape: Where it goes in the hand, see :func:`hold_model`.
        texture: Its texture for the game, e.g. ``"mymod:item/ogre_club_in_hand"``.
        shelf: Write the pose for the shelf (the game has none before 1.21.9).
    """
    display = {
        name: {
            "rotation": list(pose.rotation),
            "translation": list(pose.translation),
            "scale": [pose.scale] * 3,
        }
        for name, pose in shape.displays.items()
        if shelf or name != "on_shelf"
    }
    return {
        "textures": {"texture": texture, "particle": "#texture"},
        "elements": model_elements(model, shape),
        "display": display,
    }
