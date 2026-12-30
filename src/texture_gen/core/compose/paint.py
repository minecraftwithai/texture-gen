"""Paint a ``ComposeSpec``: layers over a (material, shade) index map, then colors."""

from collections.abc import Mapping
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from texture_gen.core.compose.coat import coat_cells
from texture_gen.core.compose.materials import (
    material_ramp,
    material_rng,
    pattern_field,
    pattern_levels,
    vanilla_texture_of,
)
from texture_gen.core.compose.rasterize import Cells, Mask, drawing_cells, rasterize
from texture_gen.core.model.uv import Rect, target_rects
from texture_gen.core.reference import Clusters
from texture_gen.domain.color import Color, Palette
from texture_gen.domain.compose import (
    Coat,
    ComposeSpec,
    Drawing,
    Grid,
    LayerSpec,
    MaterialSpec,
    drawing_text,
    ref_index,
)
from texture_gen.domain.model import CubeSpec, ModelSpec, PartFace, PartSpec
from texture_gen.domain.sprite import EMPTY_CELL
from texture_gen.domain.types import RGBAImage
from texture_gen.errors import SpecError

type IntMap = NDArray[np.int16]

NO_MATERIAL = -1
_THIRD = 1.0 / 3.0
_OPPOSITE = {
    PartFace.FRONT: PartFace.BACK,
    PartFace.BACK: PartFace.FRONT,
    PartFace.LEFT: PartFace.RIGHT,
    PartFace.RIGHT: PartFace.LEFT,
    PartFace.TOP: PartFace.BOTTOM,
    PartFace.BOTTOM: PartFace.TOP,
}


@dataclass(frozen=True, eq=False)
class Stroke:
    """What a layer paints with one material.

    Attributes:
        paint: Name of the material (see :func:`paint_materials`); ``None`` erases.
        pieces: Pixels it covers, one mask per face (or one for the whole canvas).
    """

    paint: str | None
    pieces: list[Mask]


def _paint_name(paint: Color | str) -> str:
    """Name of what a legend character paints: a material, or a color's hex string."""
    return paint.to_hex() if isinstance(paint, Color) else paint


def paint_materials(spec: ComposeSpec) -> dict[str, MaterialSpec]:
    """Everything the layers can paint with: the materials, then each distinct legend color.

    A legend color is a material of one shade, named by its hex string (which can never be the
    name of a material).
    """
    exact = {
        paint.to_hex(): MaterialSpec(color=paint, shades=1)
        for paint in spec.legend.values()
        if isinstance(paint, Color)
    }
    return {**spec.materials, **exact}


def vanilla_patterns(spec: ComposeSpec) -> list[str]:
    """The vanilla textures the materials draw from, without repeats, in material order."""
    names = (vanilla_texture_of(material) for material in spec.materials.values())
    return list(dict.fromkeys(name for name in names if name is not None))


def _group_color(index: int, colors: tuple[Color, ...], user: str) -> Color:
    if index >= len(colors):
        groups = "1 group" if len(colors) == 1 else f"{len(colors)} groups"
        msg = (
            f"{user} uses 'ref:{index}', but the reference has {groups} "
            f"(ref:0..ref:{len(colors) - 1}); see analyze_reference"
        )
        raise SpecError(msg)
    return colors[index]


def resolve_references(spec: ComposeSpec, colors: tuple[Color, ...]) -> ComposeSpec:
    """Replace every ``'ref:N'`` of the materials and the legend with color group ``N``.

    Raises:
        SpecError: ``N`` is not a group of the reference (the message says how many there are).
    """
    materials = dict(spec.materials)
    for name, material in spec.materials.items():
        index = ref_index(material.color)
        if index is not None:
            color = _group_color(index, colors, f"material {name!r}")
            materials[name] = material.model_copy(update={"color": color})
    legend = dict(spec.legend)
    for key, paint in spec.legend.items():
        index = ref_index(paint)
        if index is not None:
            legend[key] = _group_color(index, colors, f"legend {key!r}")
    return spec.model_copy(update={"materials": materials, "legend": legend})


def compose_palette(spec: ComposeSpec) -> Palette:
    """The palette of a composed texture: a ramp per material, then the legend's exact colors.

    Palettes are about color, not alpha: see-through paints enter as solid ones (SPEC-027).
    """
    ramps = (material_ramp(material) for material in paint_materials(spec).values())
    return Palette(ramps=tuple(tuple(color.solid for color in ramp) for ramp in ramps))


def paint_tones(spec: ComposeSpec) -> dict[str, tuple[tuple[int, int, int], ...]]:
    """The solid colors each legend character and each material paints (SPEC-029)."""
    ramps = {
        name: tuple(color.rgba[:3] for color in material_ramp(material))
        for name, material in paint_materials(spec).items()
    }
    materials = {name: ramps[name] for name in spec.materials}
    return {**materials, **{key: ramps[_paint_name(paint)] for key, paint in spec.legend.items()}}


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


def _layer_cubes(layer: LayerSpec, model: ModelSpec | None) -> tuple[CubeSpec, ...]:
    """The boxes a part layer paints (see :func:`_layer_parts` for the errors)."""
    parts = _layer_parts(layer, model)
    if layer.cube is None:
        return tuple(cube for part in parts for cube in part.cubes)
    return tuple(part.cubes[layer.cube] for part in parts)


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
    pieces = [
        _placed(layer_mask(layer, rect[3], rect[2], reference), rect, height, width)
        for rect in _target_faces(layer, model)
    ]
    if not layer.through:
        return pieces
    return pieces + [
        _placed(_turned(layer_mask(layer, rect[3], rect[2], reference), layer), rect, height, width)
        for rect in _target_faces(layer, model, behind=True)
    ]


def _turned(drawing: np.ndarray, layer: LayerSpec) -> np.ndarray:
    """A drawing as seen from behind its face (top and bottom are laid out the same way)."""
    return drawing if layer.face in (PartFace.TOP, PartFace.BOTTOM) else drawing[:, ::-1]


def _target_faces(layer: LayerSpec, model: ModelSpec | None, *, behind: bool = False) -> list[Rect]:
    """Atlas rectangles of the faces a part layer paints (or of the opposite ones).

    Raises:
        SpecError: No model, or an unknown part or cube.
    """
    face = _OPPOSITE[layer.face] if behind else layer.face
    return [rect for cube in _layer_cubes(layer, model) for rect in target_rects(cube, face)]


def _layer_parts(layer: LayerSpec, model: ModelSpec | None) -> tuple[PartSpec, ...]:
    """The part a layer names, or every copy of a repeated one.

    Raises:
        SpecError: No model, or an unknown part or cube index (the message lists the valid ones).
    """
    if model is None:
        msg = f"layer paints part {layer.part!r}, but the texture has no model"
        raise SpecError(msg)
    try:
        parts = model.group(layer.part or "")
    except KeyError as exc:
        raise SpecError(str(exc.args[0])) from None
    part = parts[0]
    if layer.cube is not None and layer.cube >= len(part.cubes):
        msg = (
            f"part {part.name!r} has {len(part.cubes)} cube(s): use cube 0.."
            f"{len(part.cubes) - 1} or leave 'cube' out"
        )
        raise SpecError(msg)
    return parts


def _check_grid_fits(grid: Grid, width: int, height: int, where: str) -> None:
    """A drawing cut by the border is a mistake, not a style: say both sizes.

    Raises:
        SpecError: Some row or column of the grid is outside.
    """
    inside_x = grid.x >= 0 and grid.x + grid.width <= width
    inside_y = grid.y >= 0 and grid.y + grid.height <= height
    if not (inside_x and inside_y):
        msg = (
            f"the grid is {grid.width}x{grid.height} at ({grid.x}, {grid.y}) and does not fit "
            f"{where} ({width}x{height}): change its size, x or y"
        )
        raise SpecError(msg)


def _drawing_strokes(
    layer: LayerSpec,
    drawing: Drawing,
    legend: Mapping[str, str],
    canvas: tuple[int, int],
    model: ModelSpec | None,
) -> list[Stroke]:
    """One stroke per thing the characters of a drawing paint (or a single erasing one)."""
    height, width = canvas
    if layer.part is None:
        targets: list[Rect] = [(0, 0, width, height)]
        if isinstance(drawing, Grid):
            _check_grid_fits(drawing, width, height, "the canvas")
    else:
        targets = _target_faces(layer, model)
        # 'all' has faces of different sizes: the drawing is clipped to each
        if isinstance(drawing, Grid) and layer.face is not PartFace.ALL:
            where = f"face '{layer.face}' of part {layer.part!r}"
            for _, _, w, h in targets:
                _check_grid_fits(drawing, w, h, where)
    placed = [(drawing_cells(drawing, rect[3], rect[2], layer.mirror), rect) for rect in targets]
    if layer.through:
        placed += [
            (_turned(drawing_cells(drawing, rect[3], rect[2], layer.mirror), layer), rect)
            for rect in _target_faces(layer, model, behind=True)
        ]
    return _strokes_of(layer, drawing, legend, placed, canvas)


def _strokes_of(
    layer: LayerSpec,
    drawing: Drawing,
    legend: Mapping[str, str],
    placed: list[tuple[Cells, Rect]],
    canvas: tuple[int, int],
) -> list[Stroke]:
    """The strokes of characters already worked out, each block with its place on the canvas."""
    height, width = canvas
    if layer.erase:
        return [Stroke(None, [_placed(c != EMPTY_CELL, r, height, width) for c, r in placed])]
    chars: dict[str, list[str]] = {}
    for char in dict.fromkeys("".join(drawing_text(drawing))):
        if char != EMPTY_CELL:
            chars.setdefault(legend[char], []).append(char)
    return [
        Stroke(name, [_placed(np.isin(c, used), r, height, width) for c, r in placed])
        for name, used in chars.items()
    ]


def layer_strokes(  # noqa: PLR0913  (keyword-only seed)
    spec: ComposeSpec,
    layer: LayerSpec,
    canvas: tuple[int, int],
    reference: Clusters | None = None,
    model: ModelSpec | None = None,
    *,
    seed: int = 0,
) -> list[Stroke]:
    """What a layer paints: one stroke for a shape, one per color or material for a drawing.

    Args:
        spec: The compose spec (its legend must be resolved).
        layer: The layer.
        canvas: Canvas ``(height, width)``.
        reference: Color groups of the reference image (``region`` shapes).
        model: The entity model ``part`` refers to.
        seed: The spec seed (``coat`` shapes).

    Raises:
        SpecError: A grid that does not fit, or what :func:`layer_pieces` raises.
    """
    if isinstance(layer.shape, Drawing):
        legend = {key: _paint_name(paint) for key, paint in spec.legend.items()}
        if isinstance(layer.shape, Coat):
            cells = coat_cells(layer.shape, layer, _layer_parts(layer, model), canvas, seed)
            whole = (0, 0, canvas[1], canvas[0])
            return _strokes_of(layer, layer.shape, legend, [(cells, whole)], canvas)
        return _drawing_strokes(layer, layer.shape, legend, canvas, model)
    paint = None if layer.erase else layer.material
    return [Stroke(paint, layer_pieces(layer, *canvas, reference, model))]


def _offsets(pieces: list[Mask], shading: str) -> IntMap:
    """Shade offsets of a layer: each piece (face) is shaded on its own."""
    offsets = np.zeros(pieces[0].shape, dtype=np.int16)
    for piece in pieces:
        offsets[piece] = shading_offsets(piece, shading)[piece]
    return offsets


def paint_layers(
    spec: ComposeSpec,
    strokes: list[list[Stroke]],
    levels: Mapping[str, IntMap],
    shape: tuple[int, int],
) -> tuple[IntMap, IntMap]:
    """Paint every layer in order over an index map.

    Args:
        spec: The compose spec.
        strokes: The strokes of each layer (same order as ``spec.layers``), see
            :func:`layer_strokes`.
        levels: Pattern shade index of each material over the canvas.
        shape: Canvas ``(height, width)``.

    Returns:
        ``(material, shade)`` index maps, with the materials numbered as in
        :func:`paint_materials`; ``NO_MATERIAL`` is transparent.

    Raises:
        SpecError: A layer covers no pixel.
    """
    materials = paint_materials(spec)
    names = list(materials)
    material = np.full(shape, NO_MATERIAL, dtype=np.int16)
    shade = np.zeros(shape, dtype=np.int16)
    for index, (layer, painted) in enumerate(zip(spec.layers, strokes, strict=True)):
        if not any(piece.any() for stroke in painted for piece in stroke.pieces):
            where = (
                f"the faces of part {layer.part!r}"
                if layer.part is not None
                else f"the canvas ({shape[1]}x{shape[0]})"
            )
            msg = f"layers[{index}] covers no pixel: its shape is outside {where} or too small"
            raise SpecError(msg)
        for stroke in painted:
            mask = np.logical_or.reduce(stroke.pieces)
            if stroke.paint is None:
                material[mask] = NO_MATERIAL
                continue
            top = materials[stroke.paint].shades - 1
            offsets = _offsets(stroke.pieces, layer.shading)
            material[mask] = names.index(stroke.paint)
            shade[mask] = np.clip(levels[stroke.paint][mask] + offsets[mask], 0, top)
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
    for name, material in paint_materials(spec).items():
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
    for index, mat in enumerate(paint_materials(spec).values()):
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
    strokes = [
        _layer_strokes_at(index, spec, (height, width), reference, model, seed=seed)
        for index in range(len(spec.layers))
    ]
    return paint_layers(spec, strokes, levels, (height, width))


def _layer_strokes_at(  # noqa: PLR0913  (what layer_strokes takes)
    index: int,
    spec: ComposeSpec,
    canvas: tuple[int, int],
    reference: Clusters | None,
    model: ModelSpec | None,
    *,
    seed: int,
) -> list[Stroke]:
    """:func:`layer_strokes` of ``spec.layers[index]``, naming the layer in the errors."""
    try:
        return layer_strokes(spec, spec.layers[index], canvas, reference, model, seed=seed)
    except SpecError as exc:
        msg = f"layers[{index}]: {exc}"
        raise SpecError(msg) from exc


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
        The RGBA texture: every visible color is a shade of a material ramp or a legend color.

    Raises:
        SpecError: A layer covers no pixel, a grid does not fit, a vanilla pattern texture is
            missing, or a part or cube does not exist.
    """
    material, shade = compose_maps(
        spec, height, width, seed=seed, vanilla=vanilla, reference=reference, model=model
    )
    return colorize(spec, material, shade)


def emissive_layer(spec: ComposeSpec, material: IntMap, img: RGBAImage) -> RGBAImage | None:
    """The pixels of ``img`` painted with ``emissive`` materials (``None`` if there are none)."""
    glowing = [i for i, mat in enumerate(paint_materials(spec).values()) if mat.emissive]
    if not glowing:
        return None
    out = np.zeros_like(img)
    where = np.isin(material, glowing)
    out[where] = img[where]
    return out
