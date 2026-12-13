"""``stone``: fBm noise with cellular spots, mapped to the ramp with the middle tone dominant."""

import numpy as np

from texture_gen.core.generators.common import paint, params_as
from texture_gen.core.generators.noise import fbm, to_levels, tone_weights, worley
from texture_gen.core.generators.registry import pick_ramp, register_generator
from texture_gen.domain.base import DomainModel
from texture_gen.domain.color import Palette
from texture_gen.domain.generators import StoneParams
from texture_gen.domain.types import RGBAImage

DEFAULT_TONES = 5


@register_generator("stone", StoneParams, example={"scale": 4, "octaves": 3, "spots": 0.35})
def stone(size: int, palette: Palette, params: DomainModel, rng: np.random.Generator) -> RGBAImage:
    """Stone-like block: smooth noise with spots, mostly the middle tone, rare extremes.

    Uses ``tones`` shades spread over ramp ``ramp``, in the shares of
    :func:`~texture_gen.core.generators.noise.tone_weights`. Seamless by construction.
    """
    p = params_as(params, StoneParams)
    ramp = pick_ramp(palette, p.ramp, "ramp")
    tones = min(p.tones or DEFAULT_TONES, len(ramp))
    picks = np.unique(np.rint(np.linspace(0, len(ramp) - 1, tones)).astype(np.intp))
    values = fbm(size, p.scale, p.octaves, p.roughness, rng)
    if p.spots > 0:
        values = (1 - p.spots) * values + p.spots * (1 - worley(size, p.scale, rng))
    levels = to_levels(values, tone_weights(len(picks)))
    return paint(ramp, picks[levels])
