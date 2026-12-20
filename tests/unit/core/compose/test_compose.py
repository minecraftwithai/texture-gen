"""SPEC-018 CA3-CA6 and CA8: materials, layers, shading and determinism of ``compose``."""

from typing import Any

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from scipy import stats

from helpers.vanilla import fake_animation, fake_stone
from texture_gen.core.color.oklab import srgb_to_oklab
from texture_gen.core.compose import compose, material_ramp, pattern_field, vanilla_patterns
from texture_gen.domain.compose import ComposeSpec, MaterialSpec
from texture_gen.errors import SpecError

GREY = "#7a7a7a"


def _spec(materials: dict[str, Any], layers: list[dict[str, Any]]) -> ComposeSpec:
    return ComposeSpec.model_validate({"materials": materials, "layers": layers})


def _colors(img: np.ndarray) -> set[tuple[int, int, int]]:
    visible = img[img[..., 3] > 0][:, :3]
    return {tuple(int(c) for c in px) for px in visible}


def _ramp_colors(material: MaterialSpec) -> set[tuple[int, int, int]]:
    return {color.rgba[:3] for color in material_ramp(material)}


def _lightness(img: np.ndarray) -> np.ndarray:
    return np.asarray(srgb_to_oklab(img[..., :3].astype(np.float64) / 255.0))[..., 0]


def test_ramp_has_the_requested_shades() -> None:
    ramp = material_ramp(MaterialSpec(color=GREY, shades=5))  # type: ignore[arg-type]
    assert len(ramp) == 5


def test_every_color_belongs_to_a_material_ramp() -> None:
    spec = _spec(
        {
            "stone": {"color": GREY, "pattern": "noise"},
            "ruby": {"color": "#b3283a", "shades": 3, "pattern": "vanilla:block/stone"},
        },
        [
            {"material": "stone"},
            {"shape": {"type": "ellipse", "cx": 8, "cy": 8, "rx": 4, "ry": 4},
             "material": "ruby", "shading": "dome"},
        ],
    )  # fmt: skip
    img = compose(spec, 16, 16, seed=1, vanilla={"block/stone": fake_stone()})
    allowed = set().union(*(_ramp_colors(m) for m in spec.materials.values()))
    assert _colors(img) <= allowed
    assert (img[..., 3] == 255).all()


@settings(max_examples=25, deadline=None)
@given(seed=st.integers(0, 2**16), size=st.sampled_from([16, 32]))
def test_output_size_alpha_and_determinism(seed: int, size: int) -> None:
    spec = _spec(
        {"a": {"color": GREY, "pattern": "noise"}},
        [{"shape": {"type": "ellipse", "cx": size / 2, "cy": size / 2, "rx": 5, "ry": 5},
          "material": "a"}],
    )  # fmt: skip
    first = compose(spec, size, size, seed=seed, vanilla={})
    assert first.shape == (size, size, 4)
    assert set(np.unique(first[..., 3])) <= {0, 255}
    assert np.array_equal(first, compose(spec, size, size, seed=seed, vanilla={}))


def test_noise_depends_on_the_seed_and_the_material_name() -> None:
    def make(name: str, seed: int) -> np.ndarray:
        spec = _spec({name: {"color": GREY, "pattern": "noise"}}, [{"material": name}])
        return compose(spec, 16, 16, seed=seed, vanilla={})

    assert not np.array_equal(make("a", 1), make("a", 2))
    assert not np.array_equal(make("a", 1), make("b", 1))


def test_vanilla_pattern_follows_the_vanilla_drawing() -> None:
    stone = fake_stone()
    spec = _spec({"s": {"color": "#8a5a3a", "shades": 6, "pattern": "vanilla:block/stone"}},
                 [{"material": "s"}])  # fmt: skip
    img = compose(spec, 16, 16, seed=0, vanilla={"block/stone": stone})
    rho = stats.spearmanr(_lightness(stone).ravel(), _lightness(img).ravel()).statistic
    assert rho > 0.8


def test_vanilla_pattern_tiles_over_larger_canvases_and_uses_the_first_frame() -> None:
    material = MaterialSpec.model_validate({"color": GREY, "pattern": "vanilla:block/sea_lantern"})
    field = pattern_field(material, 32, 48, np.random.default_rng(0), fake_animation())
    assert field.shape == (32, 48)
    assert np.allclose(field[:16, :16], field[16:, 16:32])
    assert field.min() >= 0
    assert field.max() <= 1


def test_flat_pattern_and_zero_strength_give_the_base_tone() -> None:
    material = MaterialSpec.model_validate({"color": GREY, "shades": 5})
    flat = compose(
        _spec({"a": material.model_dump()}, [{"material": "a"}]), 8, 8, seed=0, vanilla={}
    )
    assert len(_colors(flat)) == 1
    base = material_ramp(material)[2].rgba[:3]
    assert _colors(flat) == {base}
    calm = material.model_copy(update={"pattern": "noise", "pattern_strength": 0.0})
    img = compose(_spec({"a": calm.model_dump()}, [{"material": "a"}]), 8, 8, seed=0, vanilla={})
    assert _colors(img) == {base}


def test_later_layers_cover_earlier_ones_and_erase_clears() -> None:
    spec = _spec(
        {"a": {"color": GREY}, "b": {"color": "#b3283a"}},
        [
            {"material": "a"},
            {"shape": {"type": "rect", "x": 0, "y": 0, "width": 4, "height": 4}, "material": "b"},
            {"shape": {"type": "rect", "x": 0, "y": 0, "width": 2, "height": 2}, "erase": True},
        ],
    )
    img = compose(spec, 8, 8, seed=0, vanilla={})
    assert (img[:2, :2, 3] == 0).all()
    assert tuple(img[3, 3, :3]) != tuple(img[6, 6, :3])
    assert (img[4:, 4:, 3] == 255).all()


def test_mirror_x_makes_the_silhouette_symmetric() -> None:
    spec = _spec(
        {"a": {"color": GREY}},
        [{"shape": {"type": "polygon", "points": [[2, 2], [7, 4], [2, 12]]},
          "material": "a", "mirror": "x"}],
    )  # fmt: skip
    alpha = compose(spec, 16, 16, seed=0, vanilla={})[..., 3] > 0
    assert np.array_equal(alpha, alpha[:, ::-1])
    assert alpha[6, 13]


@pytest.mark.parametrize("shading", ["bevel", "dome"])
def test_shading_lights_the_top_left(shading: str) -> None:
    spec = _spec(
        {"a": {"color": GREY, "shades": 5}},
        [{"shape": {"type": "rect", "x": 2, "y": 2, "width": 12, "height": 12},
          "material": "a", "shading": shading}],
    )  # fmt: skip
    light = _lightness(compose(spec, 16, 16, seed=0, vanilla={}))
    assert light[2, 2] > light[13, 13]


def test_an_empty_layer_is_an_error() -> None:
    spec = _spec(
        {"a": {"color": GREY}},
        [{"shape": {"type": "rect", "x": 20, "y": 20, "width": 2, "height": 2}, "material": "a"}],
    )
    with pytest.raises(SpecError, match=r"layers\[0\].*no pixel"):
        compose(spec, 16, 16, seed=0, vanilla={})


def test_missing_vanilla_pattern_is_an_error() -> None:
    spec = _spec({"a": {"color": GREY, "pattern": "vanilla:block/stone"}}, [{"material": "a"}])
    with pytest.raises(SpecError, match="block/stone"):
        compose(spec, 16, 16, seed=0, vanilla={})


def test_vanilla_patterns_lists_the_textures_to_load() -> None:
    spec = _spec(
        {
            "a": {"color": GREY, "pattern": "vanilla:block/stone"},
            "b": {"color": GREY, "pattern": "noise"},
            "c": {"color": GREY, "pattern": "vanilla:block/stone"},
        },
        [{"material": "a"}],
    )
    assert vanilla_patterns(spec) == ["block/stone"]
