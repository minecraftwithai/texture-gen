"""Generator parameter models (SPEC-005)."""

import pytest
from pydantic import ValidationError

from texture_gen.domain.generators import OreParams, StoneParams


def test_stone_defaults() -> None:
    p = StoneParams()
    assert (p.ramp, p.tones, p.scale, p.octaves) == (0, None, 4, 3)
    assert (p.roughness, p.spots) == (0.5, 0.35)


@pytest.mark.parametrize(
    "bad",
    [{"tones": 1}, {"tones": 9}, {"scale": 0}, {"octaves": 6}, {"roughness": 1.5}, {"x": 1}],
)
def test_stone_rejects_bad_values(bad: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        StoneParams.model_validate(bad)


def test_ore_defaults() -> None:
    p = OreParams()
    assert (p.base, p.base_params, p.accent_ramp) == ("stone", {}, -1)
    assert (p.clusters, p.cluster_size, p.rim) == (4, (2, 4), True)


def test_ore_accepts_cluster_size_as_list() -> None:
    assert OreParams.model_validate({"cluster_size": [3, 3]}).cluster_size == (3, 3)


@pytest.mark.parametrize(
    "bad",
    [
        {"cluster_size": [4, 2]},
        {"cluster_size": [0, 2]},
        {"cluster_size": [2, 9]},
        {"clusters": 0},
        {"clusters": 13},
        {"base": "Stone!"},
    ],
)
def test_ore_rejects_bad_values(bad: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        OreParams.model_validate(bad)


def test_params_are_frozen() -> None:
    p = StoneParams()
    with pytest.raises(ValidationError):
        p.scale = 3  # type: ignore[misc]
