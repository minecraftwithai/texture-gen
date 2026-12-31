"""Turn every 'auto' of a spec into the concrete value the pipeline will use."""

from texture_gen.core.downscale import default_method, list_downscalers
from texture_gen.core.model import Fitted, check_block, fit_angles, resolve_model
from texture_gen.domain.block import BlockSpec
from texture_gen.domain.hand import HandPose, HeldModel, HeldParent
from texture_gen.domain.model import ModelSpec
from texture_gen.domain.sketch import sketches
from texture_gen.domain.spec import DownscaleSpec, TextureSpec
from texture_gen.domain.types import Mode, TextureKind
from texture_gen.errors import SpecError

DEFAULT_EXTRACT_COLORS = {
    TextureKind.ITEM: 6,
    TextureKind.BLOCK: 8,
    TextureKind.ENTITY: 16,
    TextureKind.PARTICLE: 6,
    TextureKind.GUI: 16,
}
"""Colors extracted from the reference when ``palette.max_colors`` is null."""

_AUTO = "auto"


def _downscale_method(spec: TextureSpec) -> str:
    method = spec.downscale.method
    if method == _AUTO:
        if spec.kind is TextureKind.ITEM and not spec.downscale.preserve_edges:
            return "mode"
        return default_method(spec.kind)
    if method not in list_downscalers():
        available = ", ".join(list_downscalers())
        msg = f"unknown downscale method {method!r}: set downscale.method to auto, {available}"
        raise SpecError(msg)
    return method


def _downscale(spec: TextureSpec) -> DownscaleSpec:
    return spec.downscale.model_copy(update={"method": _downscale_method(spec)})


def _is_drawn(spec: TextureSpec) -> bool:
    """Whether the texture is a hand-made drawing: nothing is retouched unless asked (SPEC-022)."""
    if spec.compose is None:
        return False
    return spec.compose.is_drawn or any(sketch.compose.is_drawn for sketch in sketches(spec))


def _is_3d(spec: TextureSpec) -> bool:
    return spec.compose is not None and spec.compose.model is not None


def _is_3d_item(spec: TextureSpec) -> bool:
    return spec.kind is TextureKind.ITEM and _is_3d(spec)


def _in_hand(spec: TextureSpec) -> HeldParent | HandPose | HeldModel | None:
    """A 3D item is always shown in the hand, whatever way its pose was written."""
    pose = spec.in_hand
    if not _is_3d_item(spec) or isinstance(pose, HeldModel):
        return pose
    if isinstance(pose, HandPose):
        return HeldModel(thirdperson=pose.thirdperson, firstperson=pose.firstperson)
    return HeldModel()


def _tiling(spec: TextureSpec) -> str:
    if spec.post.tiling != _AUTO:
        return spec.post.tiling
    cube = spec.kind is TextureKind.BLOCK and not spec.is_plant and not _is_3d(spec)
    return "seamless" if cube and not _is_drawn(spec) else "none"


def _outline(spec: TextureSpec) -> str:
    if spec.mode is Mode.VANILLA:
        return "none"
    if spec.post.outline != _AUTO:
        return spec.post.outline
    flat = spec.is_plant or (spec.kind is TextureKind.ITEM and not _is_3d(spec))
    return "darken_base" if flat and not _is_drawn(spec) else "none"


def _remove_orphans(spec: TextureSpec) -> bool:
    value = spec.post.remove_orphans
    return not _is_drawn(spec) if value == _AUTO else bool(value)


def _block(spec: TextureSpec) -> BlockSpec | None:
    """The models of the states, with their boxes placed."""
    block = spec.block
    if block is None:
        return None
    states = {
        state: look
        if look.model is None
        else look.model_copy(update={"model": resolve_model(look.model, small=True)})
        for state, look in block.states.items()
    }
    return block.model_copy(update={"states": states})


def fitted_model(spec: TextureSpec, model: ModelSpec) -> tuple[ModelSpec, tuple[Fitted, ...]]:
    """A model as the game will show it, and the parts whose turn had to change.

    Mobs turn freely; the boxes of items and blocks do not before Minecraft 1.21.11 (SPEC-036).

    Raises:
        SpecError: A box of a block is where the game does not allow it.
    """
    changed: tuple[Fitted, ...] = ()
    if spec.kind is not TextureKind.ENTITY and not spec.rules.free_rotation:
        model, changed = fit_angles(model)
    if spec.kind is TextureKind.BLOCK:
        check_block(model)
    return model, changed


def _check_blocks(spec: TextureSpec) -> None:
    if spec.kind is not TextureKind.BLOCK or spec.compose is None:
        return
    looks = [] if spec.block is None else [look.model for look in spec.block.states.values()]
    for model in (spec.compose.model, *looks):
        if model is not None:
            fitted_model(spec, resolve_model(model, small=True))


def resolve_spec(spec: TextureSpec) -> TextureSpec:
    """Return ``spec`` with the defaults that depend on the texture kind made explicit.

    ``post.tiling``: seamless for blocks, none for items and entities. ``post.outline``:
    darken_base for items, none for blocks (always none for mode='vanilla', which keeps the
    drawing). ``post.remove_orphans``: on. A compose spec with a ``grid`` layer turns the three
    off, so the drawing comes out as written (SPEC-022).
    ``downscale.method``: edge_aware for items (mode without
    ``preserve_edges``), box for blocks. ``palette.max_colors`` with ``extract``: 6 for items, 8
    for blocks. ``reference.path`` becomes absolute. A 3D item gets a pose for the hand
    (SPEC-031). A new model (SPEC-021) gets its boxes
    placed and is checked, so the saved spec replays the same atlas. Applying it twice changes
    nothing.

    Args:
        spec: The spec as written.

    Returns:
        The resolved spec, the one that is executed, reported and saved.

    Raises:
        SpecError: If ``downscale.method`` names no registered downscaler, or a new model does
            not fit or is not valid.
    """
    post = spec.post.model_copy(
        update={
            "tiling": _tiling(spec),
            "outline": _outline(spec),
            "remove_orphans": _remove_orphans(spec),
        }
    )
    palette = spec.palette
    if palette.extract and palette.max_colors is None:
        palette = palette.model_copy(update={"max_colors": DEFAULT_EXTRACT_COLORS[spec.kind]})
    reference = spec.reference
    if reference is not None:
        reference = reference.model_copy(update={"path": reference.path.absolute()})
    compose = spec.compose
    if compose is not None and compose.reference is not None:
        guide = compose.reference.model_copy(update={"path": compose.reference.path.absolute()})
        compose = compose.model_copy(update={"reference": guide})
    small = spec.kind is not TextureKind.ENTITY
    if compose is not None and isinstance(compose.model, ModelSpec):
        compose = compose.model_copy(update={"model": resolve_model(compose.model, small=small)})
    resolved = spec.model_copy(
        update={
            "post": post,
            "palette": palette,
            "reference": reference,
            "compose": compose,
            "in_hand": _in_hand(spec),
            "downscale": _downscale(spec),
            "block": _block(spec),
        }
    )
    _check_blocks(resolved)
    return resolved
