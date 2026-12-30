"""Vanilla entity models, as data (the game keeps them in code, not in the jar).

The boxes are written as in the game's Java models (y down, the root at ``y = 24``) and
converted to the Blockbench space of :mod:`texture_gen.domain.model`:
``x = -x_java``, ``y = 24 - y_java``, ``z = z_java``. They were checked against the alpha of
the textures of Minecraft Java 26.4.1 (every opaque pixel falls on a face).
"""

from dataclasses import dataclass

from texture_gen.core.model.uv import face_rects, sides_rect, turned_faces
from texture_gen.domain.model import (
    CubeInfo,
    CubeSpec,
    ModelInfo,
    ModelSpec,
    PartInfo,
    PartSpec,
    Vec3,
)
from texture_gen.errors import SpecError

_ROOT_Y = 24.0

type _Box = tuple[tuple[int, int], Vec3, tuple[int, int, int]]
"""``(uv, java box minimum corner, size)``."""


@dataclass(frozen=True)
class VanillaModel:
    """A vanilla model and the texture it paints.

    Attributes:
        model: The boxes and atlas size.
        texture: The vanilla texture, e.g. ``'entity/iron_golem/iron_golem'``.
    """

    model: ModelSpec
    texture: str


def _cube(offset: Vec3, box: _Box, *, mirror: bool = False, inflate: float = 0.0) -> CubeSpec:
    uv, (bx, by, bz), (w, h, d) = box
    ox, oy, oz = offset
    return CubeSpec(
        origin=(-(ox + bx + w), _ROOT_Y - (oy + by + h), oz + bz),
        size=(w, h, d),
        uv=uv,
        mirror=mirror,
        inflate=inflate,
    )


def _part(
    name: str,
    offset: Vec3,
    *boxes: _Box,
    mirror: bool = False,
    inflate: float = 0.0,
    overlay: bool = False,
) -> PartSpec:
    ox, oy, oz = offset
    return PartSpec(
        name=name,
        pivot=(-ox, _ROOT_Y - oy, oz),
        cubes=tuple(_cube(offset, box, mirror=mirror, inflate=inflate) for box in boxes),
        overlay=overlay,
    )


def _iron_golem() -> ModelSpec:
    body_offset: Vec3 = (0.0, -7.0, 0.0)
    body = _part("body", body_offset, ((0, 40), (-9.0, -2.0, -6.0), (18, 12, 11)))
    waist = _cube(body_offset, ((0, 70), (-4.5, 10.0, -3.0), (9, 5, 6)), inflate=0.5)
    leg: tuple[Vec3, tuple[int, int, int]] = ((-3.5, -3.0, -3.0), (6, 16, 5))
    arm_size = (4, 30, 6)
    return ModelSpec(
        texture_width=128,
        texture_height=128,
        parts=(
            _part(
                "head",
                (0.0, -7.0, -2.0),
                ((0, 0), (-4.0, -12.0, -5.5), (8, 10, 8)),
                ((24, 0), (-1.0, -5.0, -7.5), (2, 4, 2)),
            ),
            body.model_copy(update={"cubes": (*body.cubes, waist)}),
            _part("right_arm", body_offset, ((60, 21), (-13.0, -2.5, -3.0), arm_size)),
            _part("left_arm", body_offset, ((60, 58), (9.0, -2.5, -3.0), arm_size)),
            _part("right_leg", (-4.0, 11.0, 0.0), ((37, 0), *leg)),
            _part("left_leg", (5.0, 11.0, 0.0), ((60, 0), *leg), mirror=True),
        ),
    )


def _zombie() -> ModelSpec:
    head = (-4.0, -8.0, -4.0)
    limb = (4, 12, 4)
    return ModelSpec(
        texture_width=64,
        texture_height=64,
        parts=(
            _part("head", (0.0, 0.0, 0.0), ((0, 0), head, (8, 8, 8))),
            _part("hat", (0.0, 0.0, 0.0), ((32, 0), head, (8, 8, 8)), inflate=0.5, overlay=True),
            _part("body", (0.0, 0.0, 0.0), ((16, 16), (-4.0, 0.0, -2.0), (8, 12, 4))),
            _part("right_arm", (-5.0, 2.0, 0.0), ((40, 16), (-3.0, -2.0, -2.0), limb)),
            _part("left_arm", (5.0, 2.0, 0.0), ((40, 16), (-1.0, -2.0, -2.0), limb), mirror=True),
            _part("right_leg", (-1.9, 12.0, 0.0), ((0, 16), (-2.0, 0.0, -2.0), limb)),
            _part("left_leg", (1.9, 12.0, 0.0), ((0, 16), (-2.0, 0.0, -2.0), limb), mirror=True),
        ),
    )


def _creeper() -> ModelSpec:
    leg = ((0, 16), (-2.0, 0.0, -2.0), (4, 6, 4))
    return ModelSpec(
        texture_width=64,
        texture_height=32,
        parts=(
            _part("head", (0.0, 6.0, 0.0), ((0, 0), (-4.0, -8.0, -4.0), (8, 8, 8))),
            _part("body", (0.0, 6.0, 0.0), ((16, 16), (-4.0, 0.0, -2.0), (8, 12, 4))),
            _part("right_hind_leg", (-2.0, 18.0, 4.0), leg),
            _part("left_hind_leg", (2.0, 18.0, 4.0), leg),
            _part("right_front_leg", (-2.0, 18.0, -4.0), leg),
            _part("left_front_leg", (2.0, 18.0, -4.0), leg),
        ),
    )


_MODELS = {
    "creeper": VanillaModel(_creeper(), "entity/creeper/creeper"),
    "iron_golem": VanillaModel(_iron_golem(), "entity/iron_golem/iron_golem"),
    "zombie": VanillaModel(_zombie(), "entity/zombie/zombie"),
}


def list_models() -> list[str]:
    """Names of the vanilla models, sorted."""
    return sorted(_MODELS)


def get_model(name: str) -> VanillaModel:
    """The vanilla model called ``name``.

    Raises:
        SpecError: Unknown name; the message lists the valid ones.
    """
    try:
        return _MODELS[name]
    except KeyError:
        msg = f"unknown model {name!r}: use one of {', '.join(list_models())}"
        raise SpecError(msg) from None


def model_info(name: str) -> ModelInfo:
    """What a vanilla model looks like on its atlas: parts, boxes and face rectangles.

    Raises:
        SpecError: Unknown name.
    """
    vanilla = get_model(name)
    return describe_model(name, vanilla.model, vanilla.texture)


def describe_model(name: str, model: ModelSpec, texture: str | None) -> ModelInfo:
    """What a placed model looks like on its atlas: parts, boxes and face rectangles."""
    return ModelInfo(
        name=name,
        texture=texture,
        width=model.atlas[1],
        height=model.atlas[0],
        parts=tuple(
            PartInfo(
                name=part.name,
                overlay=part.overlay,
                cubes=tuple(
                    CubeInfo(
                        index=index,
                        size=cube.size,
                        faces=face_rects(cube),
                        sides=sides_rect(cube) if cube.faces is None else None,
                        turned=turned_faces(cube),
                    )
                    for index, cube in enumerate(part.cubes)
                ),
            )
            for part in model.parts
        ),
    )
