"""Named palette presets, hand-picked ramps (not copied from game files).

New presets register through :func:`register_preset`, without touching existing code.
"""

import re
from collections.abc import Callable

from texture_gen.domain.color import SNAKE_CASE, Color, Palette
from texture_gen.errors import SpecError

type PresetFactory = Callable[[], Palette]

_PRESETS: dict[str, Palette] = {}
_NAME_RE = re.compile(SNAKE_CASE)


def register_preset(name: str) -> Callable[[PresetFactory], PresetFactory]:
    """Register the palette returned by the decorated function under ``name``.

    Args:
        name: snake_case preset name, unique.

    Returns:
        Decorator that builds the palette once, stores it and returns the function unchanged.

    Raises:
        ValueError: If the name is not snake_case or is already registered.
    """
    if not _NAME_RE.fullmatch(name):
        msg = f"preset name must be snake_case, got {name!r}"
        raise ValueError(msg)
    if name in _PRESETS:
        msg = f"preset {name!r} is already registered"
        raise ValueError(msg)

    def decorator(factory: PresetFactory) -> PresetFactory:
        _PRESETS[name] = factory()
        return factory

    return decorator


def list_presets() -> list[str]:
    """Return the registered preset names, sorted."""
    return sorted(_PRESETS)


def get_preset(name: str) -> Palette:
    """Return the palette of a preset.

    Raises:
        SpecError: If no preset has that name (the message lists the available ones).
    """
    try:
        return _PRESETS[name]
    except KeyError:
        available = ", ".join(list_presets())
        msg = f"unknown palette preset {name!r}: set palette.preset to one of: {available}"
        raise SpecError(msg) from None


def _ramp(*hexes: str) -> Palette:
    return Palette(ramps=(tuple(Color(h) for h in hexes),))


@register_preset("vanilla_stone")
def _stone() -> Palette:
    return _ramp("#4a4a50", "#616167", "#79797e", "#8f8f93", "#a7a7aa")


@register_preset("vanilla_deepslate")
def _deepslate() -> Palette:
    return _ramp("#2c2c33", "#3b3b43", "#4e4e57", "#63636b")


@register_preset("vanilla_dirt")
def _dirt() -> Palette:
    return _ramp("#4a3020", "#6a482f", "#865f3e", "#9e7651")


@register_preset("vanilla_grass")
def _grass() -> Palette:
    return _ramp("#3d6a24", "#558931", "#6ea63e", "#8bc354")


@register_preset("vanilla_wood_oak")
def _wood_oak() -> Palette:
    return _ramp("#5b4426", "#7a5e35", "#9c7c4a", "#b8965e", "#caac73")


@register_preset("vanilla_iron")
def _iron() -> Palette:
    return _ramp("#6b6866", "#9f9b97", "#c7c3be", "#e4e0da")


@register_preset("vanilla_gold")
def _gold() -> Palette:
    return _ramp("#7a4a0e", "#b8771b", "#dea82f", "#f3d45b", "#faeea0")


@register_preset("vanilla_diamond")
def _diamond() -> Palette:
    return _ramp("#165a58", "#218f89", "#3fd2c6", "#8aeee4", "#d0f9f4")


@register_preset("vanilla_netherrack")
def _netherrack() -> Palette:
    return _ramp("#4a1515", "#6a2020", "#882d2c", "#a6403e")
