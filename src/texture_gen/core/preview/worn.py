"""Armor on a player, for the preview (SPEC-039)."""

from collections.abc import Sequence

import numpy as np

from texture_gen.core.model.armor import worn_parts
from texture_gen.core.preview.figure import mannequin
from texture_gen.core.preview.model3d import VIEWS, draw_points, model_samples, sample_density
from texture_gen.core.preview.sheet import Panel
from texture_gen.domain.armor import ArmorPiece, Body
from texture_gen.domain.model import ModelSpec
from texture_gen.domain.types import RGBAImage

type Layer = tuple[RGBAImage, ModelSpec]
"""A texture of armor and the model it paints."""
WORN_SCALE = 5
PIECE_SCALE = 3
_PIECE_VIEW = (35.0, 20.0)


type View = tuple[float, float, int]
"""Yaw, pitch and scale."""


def worn(
    layers: Sequence[Layer], body: Body, pieces: Sequence[ArmorPiece], view: View
) -> RGBAImage:
    """A plain player with some pieces of armor on (all of them: ``()``)."""
    yaw, pitch, scale = view
    density = sample_density(scale)
    slim = body == "slim"
    samples = [model_samples(*mannequin(slim=slim), density)]
    for atlas, model in layers:
        shown = worn_parts(model, pieces, slim=slim)
        if shown is not None:
            samples.append(model_samples(atlas, shown, density))
    points = np.concatenate([p for p, _ in samples])
    colors = np.concatenate([c for _, c in samples])
    return draw_points(points, colors, yaw, pitch, scale)


def worn_rows(
    layer: Layer, other: Layer | None, body: Body, pieces: Sequence[ArmorPiece]
) -> list[list[Panel]]:
    """The armor on a player from four sides, and each piece of it alone.

    Args:
        layer: The texture made now.
        other: The other layer of the same material, when it is already made.
        body: Arms of the player.
        pieces: The pieces of ``layer`` to show.
    """
    both = [layer] if other is None else [other, layer]
    every: Sequence[ArmorPiece] = pieces if other is None else ()
    views = [
        Panel(label, worn(both, body, every, (yaw, pitch, WORN_SCALE)))
        for label, yaw, pitch in VIEWS
    ]
    if len(pieces) == 1 and other is None:
        return [views]
    alone = [
        Panel(piece.upper(), worn([layer], body, (piece,), (*_PIECE_VIEW, PIECE_SCALE)))
        for piece in pieces
    ]
    return [views, alone]
