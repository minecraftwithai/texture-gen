"""New models (SPEC-021): place the boxes on the atlas and check the model before painting it."""

from collections.abc import Hashable, Iterator, Mapping

import numpy as np

from texture_gen.core.model.link import expand_parts, texture_owners
from texture_gen.core.model.uv import face_rects, outside_atlas, overlapping_faces
from texture_gen.core.model.vanilla import get_model
from texture_gen.domain.model import CubeSpec, ModelSpec, PartSpec
from texture_gen.errors import SpecError

ATLAS_SIZES: tuple[tuple[int, int], ...] = (
    (64, 32),
    (64, 64),
    (128, 64),
    (128, 128),
    (256, 128),
    (256, 256),
    (512, 256),
    (512, 512),
    (1024, 512),
    (1024, 1024),
)
"""``(width, height)`` tried in order; the first one where every box fits is used."""
SMALL_ATLAS_SIZES = ((16, 16), (32, 16), (32, 32), *ATLAS_SIZES)
"""The same for items and single parts, which have few boxes."""
MAX_CUBES = 256
MAX_IMPORTED_CUBES = 1024
"""The same for a ready-made model, or with the copies: nobody has to describe those boxes."""

type _Slot = tuple[int, int]
"""``(part index, cube index)``."""


def footprint(cube: CubeSpec) -> tuple[int, int]:
    """``(width, height)`` a box takes on the atlas: ``(2d + 2w, d + h)``."""
    w, h, d = cube.uv_size
    return 2 * d + 2 * w, d + h


def _cubes(model: ModelSpec) -> Iterator[tuple[_Slot, CubeSpec]]:
    for p, part in enumerate(model.parts):
        for c, cube in enumerate(part.cubes):
            yield (p, c), cube


def _fixed_mask(model: ModelSpec, width: int, height: int) -> np.ndarray:
    mask = np.zeros((height, width), dtype=bool)
    for _, cube in _cubes(model):
        if _is_loose(cube):
            continue
        for u, v, w, h in face_rects(cube).values():
            mask[v : v + h, u : u + w] = True
    return mask


def _is_loose(cube: CubeSpec) -> bool:
    """Whether the box still needs a place on the atlas."""
    return cube.uv is None and cube.faces is None


def shelves[Key: Hashable](
    sizes: Mapping[Key, tuple[int, int]], taken: np.ndarray
) -> dict[Key, tuple[int, int]] | None:
    """Place rectangles on shelves, tallest first (ties in order), around the taken pixels.

    Args:
        sizes: ``(width, height)`` of each one.
        taken: Pixels that are not free; the placed rectangles are added to it.

    Returns:
        The top left corner of each one, or ``None`` when they do not fit.
    """
    height, width = taken.shape
    placed: dict[Key, tuple[int, int]] = {}
    x = y = shelf = 0
    for slot, (fw, fh) in sorted(sizes.items(), key=lambda item: -item[1][1]):
        if fw > width or fh > height:
            return None
        while True:
            if x + fw > width:
                x, y, shelf = 0, y + max(shelf, 1), 0
            if y + fh > height:
                return None
            if not taken[y : y + fh, x : x + fw].any():
                break
            x += 1
        taken[y : y + fh, x : x + fw] = True
        placed[slot] = (x, y)
        x += fw
        shelf = max(shelf, fh)
    return placed


def _placed(cube: CubeSpec, uv: tuple[int, int] | None) -> CubeSpec:
    return cube if uv is None else cube.model_copy(update={"uv": uv})


def _dressed(part: PartSpec, parts: tuple[PartSpec, ...], owner: int | None) -> PartSpec:
    """``part`` with the places on the atlas of the part whose texture it shows, if any."""
    if owner is None:
        return part
    pairs = zip(part.cubes, parts[owner].cubes, strict=True)
    return part.model_copy(update={"cubes": tuple(_placed(cube, own.uv) for cube, own in pairs)})


def pack_uvs(model: ModelSpec, atlas_sizes: tuple[tuple[int, int], ...] = ATLAS_SIZES) -> ModelSpec:
    """Give every box a ``uv`` and the model an atlas size.

    Boxes with a ``uv`` stay where they are. The others are put on shelves, tallest first
    (ties in part and box order), in the first of ``atlas_sizes`` where all fit, or
    in the model's own size when it has one (an explicit ``uv`` outside it is left for
    :func:`check_model` to report).

    Raises:
        SpecError: The boxes do not fit in 1024×1024 (or in the given size).
    """
    owners = texture_owners(model)
    fixed = model.texture_width is not None and model.texture_height is not None
    if model.texture_width is not None and model.texture_height is not None:
        sizes: tuple[tuple[int, int], ...] = ((model.texture_width, model.texture_height),)
    else:
        sizes = atlas_sizes
    for width, height in sizes:
        if not fixed and any(
            u + fw > width or v + fh > height
            for _, cube in _cubes(model)
            if cube.uv is not None
            for u, v, fw, fh in [(*cube.uv, *footprint(cube))]
        ):
            continue
        loose = {
            slot: footprint(cube)
            for slot, cube in _cubes(model)
            if _is_loose(cube) and slot[0] not in owners
        }
        placed = shelves(loose, _fixed_mask(model, width, height))
        if placed is None:
            continue
        parts = tuple(
            part.model_copy(
                update={
                    "cubes": tuple(
                        _placed(cube, placed.get((owners.get(p, p), c)))
                        for c, cube in enumerate(part.cubes)
                    )
                }
            )
            for p, part in enumerate(model.parts)
        )
        parts = tuple(_dressed(part, parts, owners.get(p)) for p, part in enumerate(parts))
        return model.model_copy(
            update={"texture_width": width, "texture_height": height, "parts": parts}
        )
    largest = f"{sizes[-1][0]}x{sizes[-1][1]}"
    msg = f"the model's boxes do not fit in a {largest} atlas: use fewer or smaller boxes"
    raise SpecError(msg)


def _degenerate(part: PartSpec) -> list[str]:
    return [
        f"{part.name}[{index}] has size {list(cube.size)}: at most one side may be 0"
        for index, cube in enumerate(part.cubes)
        if sum(side == 0 for side in cube.size) > 1
    ]


def check_model(model: ModelSpec) -> None:
    """Check a placed model (see :func:`pack_uvs`) before painting it.

    Raises:
        SpecError: Too many boxes, a box with two zero sides, a face outside the atlas, or two
            boxes whose faces share pixels (outside overlay parts). The message names them.
    """
    written = [part for part in model.parts if part.copy_of is None and part.texture_from is None]
    for parts, most in (
        (model.parts, MAX_IMPORTED_CUBES),
        (written, MAX_IMPORTED_CUBES if model.shared_uv else MAX_CUBES),
    ):
        count = sum(len(part.cubes) for part in parts)
        if count <= most:
            continue
        msg = f"the model has {count} boxes, more than {most}: merge some of them"
        raise SpecError(msg)
    problems = [problem for part in model.parts for problem in _degenerate(part)]
    if problems:
        raise SpecError("; ".join(problems))
    outside = outside_atlas(model)
    if outside:
        height, width = model.atlas
        msg = f"faces outside the {width}x{height} atlas: {', '.join(outside)}; fix their 'uv'"
        raise SpecError(msg)
    overlaps = [] if model.shared_uv else overlapping_faces(model)
    if overlaps:
        a, b = overlaps[0]
        msg = (
            f"boxes {a} and {b} share atlas pixels: move one 'uv' (or leave it out to have it "
            "placed), or mark the part as overlay"
        )
        raise SpecError(msg)


def resolve_model(model: str | ModelSpec, *, small: bool = False) -> ModelSpec:
    """The model to paint: a vanilla one by name, or a new one placed and checked.

    Args:
        model: The name or the model.
        small: It is an item: its atlas may be smaller than a mob's.

    Raises:
        SpecError: Unknown name, or a new model that does not fit or is not valid.
    """
    if isinstance(model, str):
        return get_model(model).model
    placed = pack_uvs(expand_parts(model), SMALL_ATLAS_SIZES if small else ATLAS_SIZES)
    check_model(placed)
    return placed
