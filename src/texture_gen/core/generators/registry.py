"""Generator protocol and registry: ``@register_generator`` adds one without touching others."""

import inspect
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, Protocol

import numpy as np

from texture_gen.domain.base import DomainModel
from texture_gen.domain.color import Palette, Ramp
from texture_gen.domain.types import RGBAImage
from texture_gen.errors import SpecError

MIN_SIZE = 8
"""Smallest texture side a generator accepts."""


class Generator(Protocol):
    """Makes a seamless ``(size, size, 4)`` block texture with palette colors only."""

    def __call__(
        self, size: int, palette: Palette, params: DomainModel, rng: np.random.Generator
    ) -> RGBAImage:
        """Generate the texture; ``params`` is an instance of the registered params model."""
        ...


@dataclass(frozen=True)
class GeneratorInfo:
    """What Claude needs to use a generator (served by the ``list_generators`` tool).

    Attributes:
        name: Registered name, used in ``faces.<face>.generator``.
        description: First line of the generator docstring.
        params_schema: JSON Schema of the parameters.
        example: Valid example parameters.
    """

    name: str
    description: str
    params_schema: dict[str, Any]
    example: dict[str, Any]


@dataclass(frozen=True)
class _Entry:
    generator: Generator
    params_model: type[DomainModel]
    example: dict[str, Any]


_GENERATORS: dict[str, _Entry] = {}


def register_generator[G: Generator](
    name: str, params_model: type[DomainModel], example: Mapping[str, Any] | None = None
) -> Callable[[G], G]:
    """Register a generator under ``name`` with its parameter model and an example.

    Raises:
        ValueError: If the name is taken or the example does not validate.
    """
    if name in _GENERATORS:
        msg = f"generator {name!r} is already registered"
        raise ValueError(msg)
    example_dict = dict(example or {})
    try:
        params_model.model_validate(example_dict)
    except ValueError as exc:
        msg = f"the example of generator {name!r} is not valid: {_one_line(exc)}"
        raise ValueError(msg) from exc

    def decorator(generator: G) -> G:
        _GENERATORS[name] = _Entry(generator, params_model, example_dict)
        return generator

    return decorator


def _one_line(exc: Exception) -> str:
    return " ".join(str(exc).split())


def _entry(name: str) -> _Entry:
    try:
        return _GENERATORS[name]
    except KeyError:
        available = ", ".join(sorted(_GENERATORS))
        msg = f"unknown generator {name!r}: use one of: {available}"
        raise SpecError(msg) from None


def get_generator(name: str) -> Generator:
    """Return the generator registered as ``name``.

    Raises:
        SpecError: If there is none (the message lists the options).
    """
    return _entry(name).generator


def list_generators() -> list[GeneratorInfo]:
    """Every registered generator, sorted by name, with its parameter schema and an example."""
    infos = []
    for name in sorted(_GENERATORS):
        entry = _GENERATORS[name]
        doc = inspect.getdoc(entry.generator) or name
        infos.append(
            GeneratorInfo(
                name=name,
                description=doc.splitlines()[0].strip(),
                params_schema=entry.params_model.model_json_schema(),
                example=dict(entry.example),
            )
        )
    return infos


def run_generator(
    name: str,
    size: int,
    palette: Palette,
    params: Mapping[str, Any],
    rng: np.random.Generator,
) -> RGBAImage:
    """Validate ``params`` and run the generator ``name``.

    Args:
        name: Registered generator name.
        size: Texture side, at least :data:`MIN_SIZE`.
        palette: Allowed colors (ramps in ``resolve_palette`` order).
        params: Raw parameters (e.g. ``FaceSpec.params``); missing ones use the defaults.
        rng: Random generator derived from the spec seed.

    Returns:
        The texture, ``(size, size, 4)``.

    Raises:
        SpecError: Unknown generator, invalid parameters or a size below :data:`MIN_SIZE`.
    """
    entry = _entry(name)
    if size < MIN_SIZE:
        msg = f"generator {name!r} needs a texture size of at least {MIN_SIZE} px, got {size}"
        raise SpecError(msg)
    try:
        model = entry.params_model.model_validate(dict(params))
    except ValueError as exc:
        msg = f"invalid parameters for generator {name!r}: {_one_line(exc)}"
        raise SpecError(msg) from exc
    return entry.generator(size, palette, model, rng)


def pick_ramp(palette: Palette, index: int, field: str) -> Ramp:
    """Ramp ``index`` of ``palette`` (negative counts from the end).

    Raises:
        SpecError: If the palette has no such ramp; the message names ``field``.
    """
    count = len(palette.ramps)
    if not -count <= index < count:
        msg = (
            f"{field}={index} but the palette has {count} ramps: use 0 to {count - 1} "
            "(or -1 for the last)"
        )
        raise SpecError(msg)
    return palette.ramps[index]
