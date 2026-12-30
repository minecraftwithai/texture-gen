"""Armor on the models of the game: its pieces, new parts and GeckoLib's names (SPEC-039)."""

from collections.abc import Collection

import numpy as np

from texture_gen.core.model.uv import face_rects
from texture_gen.core.model.vanilla import get_model
from texture_gen.domain.armor import ARMOR_MODELS, PIECES, ArmorPiece
from texture_gen.domain.model import CubeFace, ModelSpec, PartSpec
from texture_gen.domain.types import RGBAImage

GECKOLIB_BONES = {
    "helmet": "armorHead",
    "chestplate": "armorBody",
    "right_sleeve": "armorRightArm",
    "left_sleeve": "armorLeftArm",
    "right_legging": "armorRightLeg",
    "left_legging": "armorLeftLeg",
    "right_boot": "armorRightBoot",
    "left_boot": "armorLeftBoot",
}
"""The bones GeckoLib moves with the body, by the part of ``armor_full``."""
_SLIM_DROP = 0.5
"""How much lower the arms of a slim player are."""
_USUAL_ROWS = {"right_boot": ("boots", 6), "belt": ("belt", 5)}
"""Rows, from the bottom, that the game's own armors paint: more covers another piece."""
_TOLERANCE = 2


def with_armor(model: ModelSpec) -> ModelSpec:
    """New parts together with the pieces of ``armor_full`` that hold them.

    A part with the name of a piece takes its place. Applying it twice changes nothing.
    """
    own = {part.name for part in model.parts}
    base = get_model(ARMOR_MODELS["full"]).model
    missing = tuple(part for part in base.parts if part.name not in own)
    if not missing:
        return model
    kept = tuple(
        # The other side of a piece that was replaced has its own drawing.
        part.model_copy(update={"texture_from": None, "cubes": _loose(part)})
        if part.texture_from in own
        else part
        for part in missing
    )
    return model.model_copy(update={"parts": (*kept, *model.parts)})


def _loose(part: PartSpec) -> tuple[object, ...]:
    return tuple(cube.model_copy(update={"uv": None}) for cube in part.cubes)


def _root(model: ModelSpec, part: PartSpec) -> str:
    parents = {one.name: one.parent for one in model.parts}
    name = part.name
    while (above := parents.get(name)) is not None:
        name = above
    return name


def worn_parts(
    model: ModelSpec, pieces: Collection[ArmorPiece] = (), *, slim: bool = False
) -> ModelSpec | None:
    """Only what some pieces show (all of them: ``()``), with what they hold.

    Args:
        model: A placed armor model.
        pieces: The pieces worn.
        slim: The player has slim arms, whose joints are half a pixel lower.

    Returns:
        The model, or ``None`` when it has none of those pieces.
    """
    roots = {name for piece in pieces or PIECES for name in PIECES[piece]}
    parts = []
    for part in model.parts:
        root = _root(model, part)
        if root in roots or (not pieces and root not in PIECES):
            lower = slim and root.endswith("_sleeve")
            parts.append(_lowered(part) if lower else part)
    return model.model_copy(update={"parts": tuple(parts)}) if parts else None


def _lowered(part: PartSpec) -> PartSpec:
    x, y, z = part.pivot
    cubes = tuple(
        cube.model_copy(
            update={"origin": (cube.origin[0], cube.origin[1] - _SLIM_DROP, cube.origin[2])}
        )
        for cube in part.cubes
    )
    return part.model_copy(update={"pivot": (x, y - _SLIM_DROP, z), "cubes": cubes})


def high_rows(atlas: RGBAImage, model: ModelSpec) -> list[tuple[str, int, int]]:
    """Pieces painted higher than in the game: ``(piece, rows painted, rows usual)``."""
    found = []
    for part in model.parts:
        if part.name not in _USUAL_ROWS:
            continue
        label, usual = _USUAL_ROWS[part.name]
        rects = face_rects(part.cubes[0])
        rows = [
            atlas[v : v + h, u : u + w, 3].any(axis=1)
            for face, (u, v, w, h) in rects.items()
            if face not in (CubeFace.TOP, CubeFace.BOTTOM)
        ]
        painted = np.flatnonzero(np.any(rows, axis=0))
        tall = len(rows[0]) - int(painted[0]) if len(painted) else 0
        if tall > usual + _TOLERANCE:
            found.append((label, tall, usual))
    return found
