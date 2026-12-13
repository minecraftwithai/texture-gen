"""Generator registry (SPEC-005): registration, lookup, listing (CA6) and run_generator."""

import json
from typing import Any

import numpy as np
import pytest

from texture_gen.core.color.presets import get_preset
from texture_gen.core.generators import (
    GeneratorInfo,
    get_generator,
    list_generators,
    register_generator,
    registry,
    run_generator,
)
from texture_gen.domain.base import DomainModel
from texture_gen.domain.color import Palette
from texture_gen.domain.types import RGBAImage
from texture_gen.errors import SpecError

STONE = get_preset("vanilla_stone")
ORE_PALETTE = Palette(ramps=(*STONE.ramps, *get_preset("vanilla_diamond").ramps))


class FlatParams(DomainModel):
    level: int = 0


@pytest.fixture
def scratch_registry(monkeypatch: pytest.MonkeyPatch) -> None:
    """Register test generators in a copy of the registry, dropped after the test."""
    monkeypatch.setattr(registry, "_GENERATORS", dict(registry._GENERATORS))


def _flat(size: int, palette: Palette, params: DomainModel, rng: np.random.Generator) -> RGBAImage:
    """Fill the texture with one palette color."""
    assert isinstance(params, FlatParams)
    img = np.zeros((size, size, 4), dtype=np.uint8)
    img[...] = palette.colors[params.level].rgba
    return img


@pytest.mark.usefixtures("scratch_registry")
def test_new_generator_plugs_in_without_other_changes() -> None:
    register_generator("flat_test", FlatParams, example={"level": 1})(_flat)
    assert "flat_test" in [g.name for g in list_generators()]
    img = run_generator("flat_test", 8, STONE, {"level": 2}, np.random.default_rng(0))
    assert tuple(img[0, 0]) == STONE.colors[2].rgba
    assert get_generator("flat_test") is _flat


@pytest.mark.usefixtures("scratch_registry")
def test_duplicate_name_is_rejected() -> None:
    register_generator("flat_test", FlatParams)(_flat)
    with pytest.raises(ValueError, match="already registered"):
        register_generator("flat_test", FlatParams)(_flat)


@pytest.mark.usefixtures("scratch_registry")
def test_invalid_example_is_rejected_at_registration() -> None:
    with pytest.raises(ValueError, match="example"):
        register_generator("flat_test", FlatParams, example={"level": "high"})(_flat)


def test_unknown_generator_lists_the_options() -> None:
    with pytest.raises(SpecError, match="stone"):
        get_generator("marble")
    with pytest.raises(SpecError, match="marble"):
        run_generator("marble", 16, STONE, {}, np.random.default_rng(0))


def test_invalid_params_become_spec_errors() -> None:
    with pytest.raises(SpecError, match=r"stone.*octaves"):
        run_generator("stone", 16, STONE, {"octaves": 99}, np.random.default_rng(0))
    with pytest.raises(SpecError, match=r"stone.*colour"):
        run_generator("stone", 16, STONE, {"colour": 1}, np.random.default_rng(0))


def test_size_must_be_at_least_8() -> None:
    with pytest.raises(SpecError, match="8"):
        run_generator("stone", 4, STONE, {}, np.random.default_rng(0))


# --- CA6 -------------------------------------------------------------------------------------
def test_list_generators_has_the_mvp_generators_sorted() -> None:
    names = [g.name for g in list_generators()]
    assert {"stone", "ore"} <= set(names)
    assert names == sorted(names)


@pytest.mark.parametrize("info", list_generators(), ids=lambda g: g.name)
def test_every_generator_has_schema_description_and_valid_example(info: GeneratorInfo) -> None:
    assert info.description
    assert info.description == info.description.strip()
    assert info.params_schema["type"] == "object"
    assert set(info.example) <= set(info.params_schema["properties"])
    img = run_generator(info.name, 16, ORE_PALETTE, info.example, np.random.default_rng(0))
    assert img.shape == (16, 16, 4)


def test_info_is_json_ready() -> None:

    for info in list_generators():
        payload: dict[str, Any] = {
            "name": info.name,
            "description": info.description,
            "params": info.params_schema,
            "example": info.example,
        }
        assert json.loads(json.dumps(payload)) == payload
