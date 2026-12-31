"""Replace ``sprite`` layers by plain grids, so the saved spec stands on its own (SPEC-025)."""

from collections.abc import Callable

from texture_gen.core.sprite.read import CHARACTERS
from texture_gen.core.sprite.transform import edited_cells
from texture_gen.domain.color import Color
from texture_gen.domain.compose import ComposeSpec, Grid, LayerSpec, LegendValue
from texture_gen.domain.sprite import EMPTY_CELL, Sprite, SpriteShape
from texture_gen.errors import SpecError

type LoadSprite = Callable[[SpriteShape], Sprite]
"""Gives the whole drawing a layer names; its edits, the box too, come after."""


def _sprite_colors(sprite: Sprite, shape: SpriteShape) -> dict[str, Color]:
    unknown = shape.colors.keys() - sprite.legend.keys()
    if unknown:
        known = ", ".join(f"'{key}'" for key in sprite.legend)
        msg = f"'colors' names {sorted(unknown)}, not in the legend of {sprite.name!r}: {known}"
        raise SpecError(msg)
    return {**sprite.legend, **shape.colors}


def _key_for(color: Color, wanted: str, legend: dict[str, LegendValue]) -> str:
    """The legend character of ``color``: the one it has, else ``wanted`` or a free one."""
    for known, paint in legend.items():
        if paint == color:
            return str(known)
    candidates: tuple[str, ...] = (wanted, *CHARACTERS)
    for key in candidates:
        if key not in legend:
            legend[key] = color
            return key
    msg = "too many colors: the sprites and the legend need more characters than there are"
    raise SpecError(msg)


def _grid_layer(
    layer: LayerSpec, sprite: Sprite, legend: dict[str, LegendValue], canvas: tuple[int, int]
) -> LayerSpec:
    shape = layer.shape
    assert isinstance(shape, SpriteShape)
    cells = edited_cells(sprite, shape)
    height, width = cells.shape
    down, across = canvas
    if layer.part is None and (height > down or width > across):
        msg = (
            f"the sprite {sprite.name!r} is {width}x{height}, larger than the {across}x{down} "
            f"texture: take a 'box' of it, import it again with pixels={min(canvas)}, or use a "
            "larger size"
        )
        raise SpecError(msg)
    colors = _sprite_colors(sprite, shape)
    used = [str(c) for c in dict.fromkeys(cells.reshape(-1).tolist()) if c != EMPTY_CELL]
    keys = {char: _key_for(colors[char], char, legend) for char in sorted(used)}
    rows = tuple("".join(keys.get(str(c), EMPTY_CELL) for c in row) for row in cells)
    center = (0, 0) if layer.part is not None else ((across - width) // 2, (down - height) // 2)
    grid = Grid(
        rows=rows,
        x=center[0] if shape.x is None else shape.x,
        y=center[1] if shape.y is None else shape.y,
    )
    return layer.model_copy(update={"shape": grid})


def expand_sprites(compose: ComposeSpec, canvas: tuple[int, int], load: LoadSprite) -> ComposeSpec:
    """Turn every ``sprite`` layer into a ``grid`` with the same pixels and add its colors.

    Args:
        compose: The spec as written.
        canvas: Its ``(height, width)``, to center sprites without a position.
        load: Gives the sprite a layer names.

    Returns:
        An equivalent spec without ``sprite`` shapes (the same one if it had none).

    Raises:
        SpecError: An edit does not fit its sprite; the message names the layer.
    """
    if not any(isinstance(layer.shape, SpriteShape) for _, layer in compose.named_layers()):
        return compose
    legend = dict(compose.legend)

    def expand(layers: tuple[LayerSpec, ...], where: str) -> tuple[LayerSpec, ...]:
        out = []
        for index, layer in enumerate(layers):
            if not isinstance(layer.shape, SpriteShape):
                out.append(layer)
                continue
            try:
                out.append(_grid_layer(layer, load(layer.shape), legend, canvas))
            except SpecError as exc:
                msg = f"{where}[{index}]: {exc}"
                raise SpecError(msg) from exc
        return tuple(out)

    layers = expand(compose.layers, "layers")
    faces = {face: expand(own, f"faces.{face}") for face, own in compose.faces.items()}
    return compose.model_copy(update={"layers": layers, "faces": faces, "legend": legend})
