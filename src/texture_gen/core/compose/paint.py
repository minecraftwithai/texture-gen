"""Paint a ``ComposeSpec``: layers of shapes over a (material, shade) index map, then colors."""

from collections.abc import Mapping

import numpy as np
from numpy.typing import NDArray

from texture_gen.core.compose.materials import (
    material_ramp,
    material_rng,
    pattern_field,
    pattern_levels,
    vanilla_texture_of,
)
from texture_gen.core.compose.rasterize import Mask, rasterize
from texture_gen.core.model.uv import Rect, target_rects
from texture_gen.core.reference import Clusters
from texture_gen.domain.color import Color, Palette
from texture_gen.domain.compose import ComposeSpec, LayerSpec, ref_index
from texture_gen.domain.model import CubeSpec, ModelSpec
from texture_gen.domain.types import RGBAImage
from texture_gen.errors import SpecError

type IntMap = NDArray[np.int16]

NO_MATERIAL = -1
_THIRD = 1.0 / 3.0


def vanilla_patterns(spec: ComposeSpec) -> list[str]:
    """The vanilla textures the materials draw from, without repeats, in material order."""
    names = (vanilla_texture_of(material) for material in spec.materials.values())
    return list(dict.fromkeys(name for name in names if name is not None))


def resolve_references(spec: ComposeSpec, colors: tuple[Color, ...]) -> ComposeSpec:
    """Replace every ``'ref:N'`` material color with color group ``N`` of the reference.

    Raises:
        SpecError: ``N`` is not a group of the reference (the message says how many there are).
    """
    materials = dict(spec.materials)
    for name, material in spec.materials.items():
        index = ref_index(material.color)
        if index is None:
            continue
        if index >= len(colors):
            msg = (
                f"material {name!r} uses 'ref:{index}', but the reference has {len(colors)} "
                f"groups (ref:0..ref:{len(colors) - 1}); see analyze_reference"
            )
            raise SpecError(msg)
        materials[name] = material.model_copy(update={"color": colors[index]})
    return spec.model_copy(update={"materials": materials})


def compose_palette(spec: ComposeSpec) -> Palette:
    """The palette of a composed texture: one ramp per material, in material order."""
    return Palette(ramps=tuple(material_ramp(m) for m in spec.materials.values()))


def mirrored(mask: Mask, mirror: str) -> Mask:
    """``mask`` plus its mirror image (``'x'``: left-right, ``'y'``: top-bottom)."""
    match mirror:
        case "x":
            return mask | mask[:, ::-1]
        case "y":
            return mask | mask[::-1, :]
        case _:
            return mask


def _shifted(mask: Mask, dy: int, dx: int) -> Mask:
    """``mask`` moved by ``(dy, dx)``; what enters from the border is False."""
    out = np.zeros_like(mask)
    h, w = mask.shape
    out[max(dy, 0) : h + min(dy, 0), max(dx, 0) : w + min(dx, 0)] = mask[
        max(-dy, 0) : h + min(-dy, 0), max(-dx, 0) : w + min(-dx, 0)
    ]
    return out


def shading_offsets(mask: Mask, shading: str) -> IntMap:
    """Shade offset (-1, 0 or +1) of each pixel of ``mask``; the light comes from the top left.

    ``bevel``: +1 on the top/left edge, -1 on the bottom/right edge (corners touching both stay).
    ``dome``: +1 in the top-left third of the shape's box (along the diagonal), -1 in the
    bottom-right third.
    """
    offsets = np.zeros(mask.shape, dtype=np.int16)
    if shading == "bevel":
        lit = mask & (~_shifted(mask, 1, 0) | ~_shifted(mask, 0, 1))
        dark = mask & (~_shifted(mask, -1, 0) | ~_shifted(mask, 0, -1))
        offsets[lit & ~dark] = 1
        offsets[dark & ~lit] = -1
    elif shading == "dome" and mask.any():
        ys, xs = np.nonzero(mask)
        cy, cx = (ys.min() + ys.max()) / 2, (xs.min() + xs.max()) / 2
        half_h, half_w = max((ys.max() - ys.min()) / 2, 0.5), max((xs.max() - xs.min()) / 2, 0.5)
        t = ((xs - cx) / half_w + (ys - cy) / half_h) / 2
        values = np.where(t < -_THIRD, 1, np.where(t > _THIRD, -1, 0)).astype(np.int16)
        offsets[ys, xs] = values
    return offsets


def layer_mask(
    layer: LayerSpec, height: int, width: int, reference: Clusters | None = None
) -> Mask:
    """Pixels a layer covers on the canvas (its shape and, if any, the mirror image)."""
    return mirrored(rasterize(layer.shape, height, width, reference), layer.mirror)


def _layer_cubes(layer: LayerSpec, model: ModelSpec) -> tuple[CubeSpec, ...]:
    """The boxes a part layer paints.

    Raises:
        SpecError: Unknown part or cube index (the message lists the valid ones).
    """
    try:
        part = model.part(layer.part or "")
    except KeyError as exc:
        raise SpecError(str(exc.args[0])) from None
    if layer.cube is None:
        return part.cubes
    if layer.cube >= len(part.cubes):
        msg = (
            f"part {part.name!r} has {len(part.cubes)} cube(s): use cube 0.."
            f"{len(part.cubes) - 1} or leave 'cube' out"
        )
        raise SpecError(msg)
    return (part.cubes[layer.cube],)


def _placed(local: Mask, rect: Rect, height: int, width: int) -> Mask:
    """A face-local mask put at its rectangle of the atlas (clipped to the atlas)."""
    u, v, w, h = rect
    out = np.zeros((height, width), dtype=bool)
    bottom, right = min(v + h, height), min(u + w, width)
    if bottom > v and right > u:
        out[v:bottom, u:right] = local[: bottom - v, : right - u]
    return out


def layer_pieces(
    layer: LayerSpec,
    height: int,
    width: int,
    reference: Clusters | None = None,
    model: ModelSpec | None = None,
) -> list[Mask]:
    """What a layer covers, one mask per face it paints (or one for the whole canvas).

    With ``part`` the shape is drawn in each face's own coordinates and put on the atlas at
    that face; ``bevel`` and ``dome`` shading are then worked out face by face.

    Raises:
        SpecError: A part layer without a model, or an unknown part or cube.
    """
    if layer.part is None:
        return [layer_mask(layer, height, width, reference)]
    if model is None:
        msg = f"layer paints part {layer.part!r}, but the texture has no model"
        raise SpecError(msg)
    return [
        _placed(layer_mask(layer, rect[3], rect[2], reference), rect, height, width)
        for cube in _layer_cubes(layer, model)
        for rect in target_rects(cube, layer.face)
    ]


def _offsets(pieces: list[Mask], shading: str) -> IntMap:
    """Shade offsets of a layer: each piece (face) is shaded on its own."""
    offsets = np.zeros(pieces[0].shape, dtype=np.int16)
    for piece in pieces:
        offsets[piece] = shading_offsets(piece, shading)[piece]
    return offsets


def paint_layers(
    spec: ComposeSpec,
    masks: list[list[Mask]],
    levels: Mapping[str, IntMap],
    shape: tuple[int, int],
) -> tuple[IntMap, IntMap]:
    """Paint every layer in order over an index map.

    Args:
        spec: The compose spec.
        masks: The pieces of each layer (same order as ``spec.layers``), see
            :func:`layer_pieces`.
        levels: Pattern shade index of each material over the canvas.
        shape: Canvas ``(height, width)``.

    Returns:
        ``(material, shade)`` index maps; material ``NO_MATERIAL`` is transparent.

    Raises:
        SpecError: A layer covers no pixel.
    """
    names = list(spec.materials)
    material = np.full(shape, NO_MATERIAL, dtype=np.int16)
    shade = np.zeros(shape, dtype=np.int16)
    for index, (layer, pieces) in enumerate(zip(spec.layers, masks, strict=True)):
        mask = np.logical_or.reduce(pieces) if pieces else np.zeros(shape, dtype=bool)
        if not mask.any():
            where = (
                f"the faces of part {layer.part!r}"
                if layer.part is not None
                else f"the canvas ({shape[1]}x{shape[0]})"
            )
            msg = f"layers[{index}] covers no pixel: its shape is outside {where} or too small"
            raise SpecError(msg)
        if layer.erase or layer.material is None:
            material[mask] = NO_MATERIAL
            continue
        top = spec.materials[layer.material].shades - 1
        offsets = _offsets(pieces, layer.shading)
        material[mask] = names.index(layer.material)
        shade[mask] = np.clip(levels[layer.material][mask] + offsets[mask], 0, top)
    return material, shade


def material_levels(
    spec: ComposeSpec,
    height: int,
    width: int,
    *,
    seed: int,
    vanilla: Mapping[str, RGBAImage],
) -> dict[str, IntMap]:
    """Pattern shade index of every material over the canvas.

    Raises:
        SpecError: A ``'vanilla:'`` pattern whose texture is missing from ``vanilla``.
    """
    levels: dict[str, IntMap] = {}
    for name, material in spec.materials.items():
        texture = vanilla_texture_of(material)
        if texture is not None and texture not in vanilla:
            msg = (
                f"material {name!r}: the vanilla texture {texture!r} of its pattern was not loaded"
            )
            raise SpecError(msg)
        source = None if texture is None else vanilla[texture]
        field = pattern_field(material, height, width, material_rng(seed, name), source)
        levels[name] = pattern_levels(material, field)
    return levels


def colorize(spec: ComposeSpec, material: IntMap, shade: IntMap) -> RGBAImage:
    """Turn ``(material, shade)`` maps into an RGBA image (transparent where no material)."""
    out = np.zeros((*material.shape, 4), dtype=np.uint8)
    for index, mat in enumerate(spec.materials.values()):
        ramp = np.array([color.rgba for color in material_ramp(mat)], dtype=np.uint8)
        where = material == index
        out[where] = ramp[shade[where]]
    return out


def compose_maps(  # noqa: PLR0913  (keyword-only inputs: seed and the loaded data)
    spec: ComposeSpec,
    height: int,
    width: int,
    *,
    seed: int,
    vanilla: Mapping[str, RGBAImage],
    reference: Clusters | None = None,
    model: ModelSpec | None = None,
) -> tuple[IntMap, IntMap]:
    """The ``(material, shade)`` index maps of ``spec`` (see :func:`compose`)."""
    levels = material_levels(spec, height, width, seed=seed, vanilla=vanilla)
    masks = [layer_pieces(layer, height, width, reference, model) for layer in spec.layers]
    return paint_layers(spec, masks, levels, (height, width))


def compose(  # noqa: PLR0913  (keyword-only inputs: seed and the loaded data)
    spec: ComposeSpec,
    height: int,
    width: int,
    *,
    seed: int,
    vanilla: Mapping[str, RGBAImage],
    reference: Clusters | None = None,
    model: ModelSpec | None = None,
) -> RGBAImage:
    """Draw ``spec`` on a ``height × width`` canvas.

    Args:
        spec: Materials and layers.
        height: Canvas height.
        width: Canvas width.
        seed: The spec seed (noise patterns).
        vanilla: The textures named by ``'vanilla:'`` patterns (see :func:`vanilla_patterns`).
        reference: Color groups of the reference image (``region`` shapes; SPEC-019). Material
            colors must already be resolved (:func:`resolve_references`).
        model: The entity model the layers' ``part`` refers to (SPEC-020); the canvas is its
            atlas.

    Returns:
        The RGBA texture: every visible color is a shade of a material ramp.

    Raises:
        SpecError: A layer covers no pixel, a vanilla pattern texture is missing, or a part or
            cube does not exist.
    """
    material, shade = compose_maps(
        spec, height, width, seed=seed, vanilla=vanilla, reference=reference, model=model
    )
    return colorize(spec, material, shade)


def emissive_layer(spec: ComposeSpec, material: IntMap, img: RGBAImage) -> RGBAImage | None:
    """The pixels of ``img`` painted with ``emissive`` materials (``None`` if there are none)."""
    glowing = [i for i, mat in enumerate(spec.materials.values()) if mat.emissive]
    if not glowing:
        return None
    out = np.zeros_like(img)
    where = np.isin(material, glowing)
    out[where] = img[where]
    return out
