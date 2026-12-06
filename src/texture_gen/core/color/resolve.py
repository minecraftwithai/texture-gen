"""Turn a ``PaletteSpec`` into a concrete ``Palette`` (preset + accents + extracted colors)."""

from texture_gen.core.color.extract import extract_palette
from texture_gen.core.color.presets import get_preset
from texture_gen.core.color.ramp import build_ramp, shift_ramp_hues
from texture_gen.domain.color import Palette, PaletteSpec, Ramp
from texture_gen.domain.types import RGBAImage
from texture_gen.errors import SpecError


def resolve_palette(
    spec: PaletteSpec, img: RGBAImage | None = None, *, default_max_colors: int = 8
) -> Palette:
    """Build the palette described by ``spec``.

    Ramps come in this order: preset, then one per accent, then the ones extracted from ``img``
    (with ``spec.ramp_hue_shift`` applied, without adding colors).

    Args:
        spec: What the palette is made of.
        img: Reference image, required when ``spec.extract`` is true.
        default_max_colors: Colors to extract when ``spec.max_colors`` is null.

    Returns:
        The resolved palette.

    Raises:
        SpecError: Unknown preset, ``extract`` without an image, or no color source at all.
    """
    ramps: list[Ramp] = []
    if spec.preset is not None:
        ramps.extend(get_preset(spec.preset).ramps)
    ramps.extend(
        tuple(build_ramp(accent.base, accent.steps, accent.hue_shift)) for accent in spec.accents
    )
    if spec.extract:
        if img is None:
            msg = (
                "palette.extract is true but there is no reference image: use mode='reference' "
                "with a reference, or set palette.extract to false"
            )
            raise SpecError(msg)
        extracted = extract_palette(img, spec.max_colors or default_max_colors)
        ramps.extend(tuple(shift_ramp_hues(r, spec.ramp_hue_shift)) for r in extracted.ramps)
    if not ramps:
        msg = (
            "the palette has no colors: set palette.preset (e.g. 'vanilla_stone'), "
            "add palette.accents, or set palette.extract to true with a reference image"
        )
        raise SpecError(msg)
    return Palette(ramps=tuple(ramps))
