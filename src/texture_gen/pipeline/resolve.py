"""Turn every 'auto' of a spec into the concrete value the pipeline will use."""

from texture_gen.core.downscale import default_method, list_downscalers
from texture_gen.core.model import resolve_model
from texture_gen.domain.model import ModelSpec
from texture_gen.domain.spec import DownscaleSpec, TextureSpec
from texture_gen.domain.types import Mode, TextureKind
from texture_gen.errors import SpecError

DEFAULT_EXTRACT_COLORS = {TextureKind.ITEM: 6, TextureKind.BLOCK: 8, TextureKind.ENTITY: 16}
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


def _outline(spec: TextureSpec) -> str:
    if spec.mode is Mode.VANILLA:
        return "none"
    if spec.post.outline == _AUTO:
        return "darken_base" if spec.kind is TextureKind.ITEM else "none"
    return spec.post.outline


def resolve_spec(spec: TextureSpec) -> TextureSpec:
    """Return ``spec`` with the defaults that depend on the texture kind made explicit.

    ``post.tiling``: seamless for blocks, none for items and entities. ``post.outline``:
    darken_base for items,
    none for blocks (always none for mode='vanilla', which keeps the drawing).
    ``downscale.method``: edge_aware for items (mode without
    ``preserve_edges``), box for blocks. ``palette.max_colors`` with ``extract``: 6 for items, 8
    for blocks. ``reference.path`` becomes absolute. A new entity model (SPEC-021) gets its boxes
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
    tiles = spec.kind is TextureKind.BLOCK
    post = spec.post
    post = post.model_copy(
        update={
            "tiling": ("seamless" if tiles else "none") if post.tiling == _AUTO else post.tiling,
            "outline": _outline(spec),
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
    if compose is not None and isinstance(compose.model, ModelSpec):
        compose = compose.model_copy(update={"model": resolve_model(compose.model)})
    return spec.model_copy(
        update={
            "post": post,
            "palette": palette,
            "reference": reference,
            "compose": compose,
            "downscale": _downscale(spec),
        }
    )
