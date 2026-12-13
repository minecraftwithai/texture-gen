"""Procedural block generators, looked up by name in a registry (SPEC-005).

Importing this package registers the built-in generators. New ones use
:func:`register_generator` with a parameter model from ``domain.generators``.
"""

from texture_gen.core.generators import ore as _ore  # noqa: F401  (registers the generator)
from texture_gen.core.generators import stone as _stone  # noqa: F401  (registers the generator)
from texture_gen.core.generators.noise import fbm, to_levels, tone_weights, value_noise, worley
from texture_gen.core.generators.registry import (
    Generator,
    get_generator,
    list_generators,
    pick_ramp,
    register_generator,
    run_generator,
)
from texture_gen.domain.catalog import GeneratorInfo

__all__ = [
    "Generator",
    "GeneratorInfo",
    "fbm",
    "get_generator",
    "list_generators",
    "pick_ramp",
    "register_generator",
    "run_generator",
    "to_levels",
    "tone_weights",
    "value_noise",
    "worley",
]
