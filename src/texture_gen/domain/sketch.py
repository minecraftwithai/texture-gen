"""The drawings a texture has besides the main one (SPEC-037, SPEC-038).

A block has one for each state, a plant one for each stage, a particle one for each frame, a screen
one for each look of each piece. They share the legend and the materials of ``compose`` and are
painted with the same stages as the main drawing.
"""

from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from typing import TYPE_CHECKING, Any

from texture_gen.domain.animation import Frame, frame_compose
from texture_gen.domain.block import BlockLook, BlockSpec, Layers, state_file
from texture_gen.domain.compose import ComposeSpec, ModelName
from texture_gen.domain.gui import NORMAL, GuiSpec, look_name
from texture_gen.domain.model import ModelSpec
from texture_gen.domain.particle import ParticleSpec
from texture_gen.domain.types import Face

if TYPE_CHECKING:
    from texture_gen.domain.spec import TextureSpec

type FaceLayers = dict[Face, Layers]
type Rewrite = Callable[[ComposeSpec, tuple[int, int] | None], ComposeSpec]
"""Changes a drawing on its own; also takes its ``(height, width)`` when it has one."""


@dataclass(frozen=True)
class Sketch:
    """One more drawing.

    Attributes:
        key: Its name inside the texture: ``'lit=true'``, ``'stage0'``, ``'stage0_upper'``.
        file: The ending of its file, after ``<name>_``.
        where: Its place in the spec, for the messages.
        compose: Everything to paint, with what is below it.
        over: It goes over the main drawing.
        size: ``(height, width)``; ``None``: the one of the texture or of the model.
    """

    key: str
    file: str
    where: str
    compose: ComposeSpec
    over: bool = False
    size: tuple[int, int] | None = None


def _alone(
    compose: ComposeSpec, layers: Layers, model: ModelName | ModelSpec | None
) -> ComposeSpec:
    """``compose`` with other layers and nothing below them, checked again."""
    fields: dict[str, Any] = {name: getattr(compose, name) for name in ComposeSpec.model_fields}
    return ComposeSpec(**(fields | {"layers": layers, "faces": {}, "model": model}))


def _look(compose: ComposeSpec, look: BlockLook) -> ComposeSpec:
    if look.model is not None:
        return _alone(compose, look.layers, look.model)
    return frame_compose(compose, Frame(layers=look.layers, faces=look.faces))


def _stages(compose: ComposeSpec, block: BlockSpec) -> list[Sketch]:
    out = []
    for index, stage in enumerate(block.stages):
        name, where = f"stage{index}", f"block.stages[{index}]"
        drawn = _checked(where, partial(frame_compose, compose, Frame(layers=stage.layers)))
        out.append(Sketch(name, name, where, drawn, over=bool(compose.layers)))
        if stage.upper:
            where += ".upper"
            upper = _checked(where, partial(_alone, compose, stage.upper, None))
            out.append(Sketch(f"{name}_upper", f"{name}_upper", where, upper))
    return out


def _frames(compose: ComposeSpec, particle: ParticleSpec) -> list[Sketch]:
    out = []
    for index, layers in enumerate(particle.frames):
        where = f"particle.frames[{index}]"
        drawn = _checked(where, partial(frame_compose, compose, Frame(layers=layers)))
        out.append(Sketch(f"frame{index}", str(index), where, drawn, over=bool(compose.layers)))
    return out


def _pieces(compose: ComposeSpec, gui: GuiSpec) -> list[Sketch]:
    out = []
    for index, piece in enumerate(gui.pieces):
        for look in piece.looks:
            where = f"gui.pieces[{index}]" + ("" if look == NORMAL else f".states[{look!r}]")
            own = piece.states.get(look, ())
            layers = own if look in piece.replace else (*piece.layers, *own)
            drawn = _checked(where, partial(_alone, compose, layers, None))
            key = f"{piece.name}.{look}"
            size = piece.size[1], piece.size[0]
            out.append(Sketch(key, look_name(piece.name, look), where, drawn, size=size))
    return out


def _checked(where: str, make: Callable[[], ComposeSpec]) -> ComposeSpec:
    try:
        return make()
    except ValueError as exc:
        errors = getattr(exc, "errors", None)
        text = errors()[0]["msg"].removeprefix("Value error, ") if errors else str(exc)
        msg = f"{where}: {text}"
        raise ValueError(msg) from exc


def sketches(spec: TextureSpec) -> tuple[Sketch, ...]:
    """Every drawing of ``spec`` besides the main one, in order.

    Raises:
        ValueError: One of them does not fit the rest of the spec; the message says where.
    """
    compose, block = spec.compose, spec.block
    if compose is None:
        return ()
    if spec.particle is not None:
        return tuple(_frames(compose, spec.particle))
    if spec.gui is not None:
        return tuple(_pieces(compose, spec.gui))
    if block is None:
        return ()
    out = [
        Sketch(
            state,
            state_file(state),
            f"block.states[{state!r}]",
            _checked(f"block.states[{state!r}]", partial(_look, compose, look)),
            over=look.model is None,
        )
        for state, look in block.states.items()
        if not look.is_main
    ]
    if block.upper:
        upper = _checked("block.upper", partial(_alone, compose, block.upper, None))
        out.append(Sketch("upper", "upper", "block.upper", upper))
    return (*out, *_stages(compose, block))


def main_sketch(spec: TextureSpec) -> str | None:
    """The drawing that stands for the texture when ``compose`` has no layers of its own."""
    if spec.compose is None or spec.compose.named_layers():
        return None
    if spec.particle is not None:
        return "frame0" if spec.particle.frames else None
    if spec.gui is not None:
        return f"{spec.gui.pieces[0].name}.{NORMAL}"
    block = spec.block
    return None if block is None or not block.stages else f"stage{len(block.stages) - 1}"


def _rewritten(compose: ComposeSpec, gui: GuiSpec, change: Rewrite) -> GuiSpec:
    pieces = []
    for piece in gui.pieces:
        size = piece.size[1], piece.size[0]
        normal = change(_alone(compose, piece.layers, None), size).layers
        states = {
            look: change(_alone(compose, own, None), size).layers
            for look, own in piece.states.items()
        }
        pieces.append(piece.model_copy(update={"layers": normal, "states": states}))
    return gui.model_copy(update={"pieces": tuple(pieces)})


def rewrite_sketches(spec: TextureSpec, change: Rewrite) -> TextureSpec:
    """``spec`` with ``change`` applied to the layers of each drawing but the main one.

    ``change`` gets each one alone, without what is below it.
    """
    compose, block, particle = spec.compose, spec.block, spec.particle
    if compose is None:
        return spec
    if spec.gui is not None:
        return spec.model_copy(update={"gui": _rewritten(compose, spec.gui, change)})
    if block is None and particle is None:
        return spec

    def layers(own: Layers, model: ModelName | ModelSpec | None = compose.model) -> Layers:
        return change(_alone(compose, own, model), None).layers if own else own

    def look(own: BlockLook) -> BlockLook:
        model = compose.model if own.model is None else own.model
        changed = change(_alone(compose, own.layers, model), None)
        update = {
            "layers": changed.layers,
            "faces": {face: layers(one) for face, one in own.faces.items()},
            "model": None if own.model is None else changed.model,
        }
        return own.model_copy(update=update)

    if particle is not None:
        frames = tuple(layers(own) for own in particle.frames)
        return spec.model_copy(update={"particle": particle.model_copy(update={"frames": frames})})
    assert block is not None
    stages = tuple(
        stage.model_copy(update={"layers": layers(stage.layers), "upper": layers(stage.upper)})
        for stage in block.stages
    )
    states = {state: look(own) for state, own in block.states.items()}
    update = {"states": states, "upper": layers(block.upper), "stages": stages}
    return spec.model_copy(update={"block": block.model_copy(update=update)})
