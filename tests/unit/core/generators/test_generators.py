"""stone and ore (SPEC-005): CA1-CA5 and CA7 (goldens)."""

import numpy as np
import pytest

from helpers.color import opaque_rgb, rgb_set
from helpers.topology import toroidal_components
from texture_gen.core.color.presets import get_preset
from texture_gen.core.generators import get_generator, run_generator
from texture_gen.core.generators.ore import grow_clusters
from texture_gen.core.preview import block_sheet
from texture_gen.core.validation import tiling_score
from texture_gen.domain.color import Color, Palette
from texture_gen.domain.generators import OreParams
from texture_gen.domain.types import Face
from texture_gen.errors import SpecError

STONE = get_preset("vanilla_stone")
DIAMOND = get_preset("vanilla_diamond")
ORE_PALETTE = Palette(ramps=(*STONE.ramps, *DIAMOND.ramps))
MVP = ["stone", "ore"]


def gen(name: str, seed: int = 0, size: int = 16, **params: object) -> np.ndarray:
    return run_generator(name, size, ORE_PALETTE, params, np.random.default_rng(seed))


def _mask_of(img: np.ndarray, colors: tuple[Color, ...]) -> np.ndarray:
    targets = np.array([c.rgba[:3] for c in colors])
    return np.any(np.all(img[..., None, :3] == targets, axis=-1), axis=-1)


# --- CA1 -------------------------------------------------------------------------------------
@pytest.mark.parametrize("name", MVP)
@pytest.mark.parametrize("size", [16, 32, 64])
def test_output_shape_and_opaque(name: str, size: int) -> None:
    img = gen(name, size=size)
    assert img.shape == (size, size, 4)
    assert img.dtype == np.uint8
    assert np.all(img[..., 3] == 255)


# --- CA2 -------------------------------------------------------------------------------------
@pytest.mark.parametrize("name", MVP)
def test_deterministic_per_seed(name: str) -> None:
    assert gen(name, seed=7).tobytes() == gen(name, seed=7).tobytes()
    assert gen(name, seed=7).tobytes() != gen(name, seed=8).tobytes()


# --- CA3 -------------------------------------------------------------------------------------
@pytest.mark.parametrize("name", MVP)
@pytest.mark.parametrize("size", [16, 32])
def test_seamless_over_20_seeds(name: str, size: int) -> None:
    scores = np.array([tiling_score(gen(name, seed=s, size=size)) for s in range(20)])
    assert scores.mean() >= 0.95
    assert (scores >= 0.9).mean() >= 0.9


# --- CA4 -------------------------------------------------------------------------------------
@pytest.mark.parametrize("name", MVP)
@pytest.mark.parametrize("seed", range(10))
def test_only_palette_colors(name: str, seed: int) -> None:
    assert opaque_rgb(gen(name, seed=seed)) <= rgb_set(ORE_PALETTE.colors)


# --- stone -----------------------------------------------------------------------------------
def test_stone_middle_tone_dominates() -> None:
    img = gen("stone", seed=3)
    counts = np.array([int(_mask_of(img, (c,)).sum()) for c in STONE.colors])
    expected = np.array([0.08, 0.22, 0.40, 0.22, 0.08]) * 256
    assert np.all(np.abs(counts - expected) <= 1)


def test_stone_tones_pick_spaced_ramp_colors() -> None:
    img = gen("stone", tones=3)
    used = opaque_rgb(img)
    assert used == rgb_set((STONE.colors[0], STONE.colors[2], STONE.colors[4]))


def test_stone_uses_the_chosen_ramp() -> None:
    assert opaque_rgb(gen("stone", ramp=-1)) <= rgb_set(DIAMOND.colors)


def test_stone_rejects_a_missing_ramp() -> None:
    with pytest.raises(SpecError, match="2 ramps"):
        gen("stone", ramp=5)


def test_stone_params_change_the_texture() -> None:
    base = gen("stone", seed=1)
    for change in ({"scale": 2}, {"octaves": 1}, {"spots": 0.0}, {"roughness": 0.9}):
        assert gen("stone", seed=1, **change).tobytes() != base.tobytes()


# --- ore / CA5 -------------------------------------------------------------------------------
@pytest.mark.parametrize("seed", range(20))
def test_ore_with_4_clusters_has_3_to_5_pieces(seed: int) -> None:
    img = gen("ore", seed=seed, clusters=4)
    assert 3 <= toroidal_components(_mask_of(img, DIAMOND.colors)) <= 5


@pytest.mark.parametrize("clusters", [1, 2, 6])
def test_ore_cluster_count_follows_the_param(clusters: int) -> None:
    img = gen("ore", seed=2, clusters=clusters)
    assert toroidal_components(_mask_of(img, DIAMOND.colors)) == clusters


def test_ore_cluster_size_sets_the_amount_of_ore() -> None:
    small = _mask_of(gen("ore", seed=4, cluster_size=[1, 1]), DIAMOND.colors).sum()
    large = _mask_of(gen("ore", seed=4, cluster_size=[4, 4]), DIAMOND.colors).sum()
    assert small == 4
    assert large > 4 * small


def test_ore_clusters_scale_with_texture_size() -> None:
    at16 = _mask_of(gen("ore", seed=4, cluster_size=[3, 3]), DIAMOND.colors).sum()
    at32 = _mask_of(gen("ore", seed=4, size=32, cluster_size=[3, 3]), DIAMOND.colors).sum()
    assert at32 >= 3 * at16


def test_ore_has_highlight_and_shadow_tones() -> None:
    img = gen("ore", seed=0, cluster_size=[3, 4])
    used = opaque_rgb(img) & rgb_set(DIAMOND.colors)
    assert DIAMOND.colors[-1].rgba[:3] in used  # top-left highlight
    assert len(used) >= 3


def test_ore_rim_darkens_the_base_below_and_right() -> None:
    darkest = (STONE.colors[0],)
    with_rim = gen("ore", seed=5, base_params={"spots": 0.0}, rim=True)
    without = gen("ore", seed=5, base_params={"spots": 0.0}, rim=False)
    assert _mask_of(with_rim, darkest).sum() > _mask_of(without, darkest).sum()
    np.testing.assert_array_equal(
        _mask_of(with_rim, DIAMOND.colors), _mask_of(without, DIAMOND.colors)
    )


def test_ore_background_is_the_base_generator() -> None:
    img = gen("ore", seed=9, clusters=1, cluster_size=[1, 1], rim=False)
    ore = _mask_of(img, DIAMOND.colors)
    base = run_generator("stone", 16, ORE_PALETTE, {}, np.random.default_rng(9).spawn(1)[0])
    np.testing.assert_array_equal(img[~ore], base[~ore])


def test_ore_errors() -> None:
    with pytest.raises(SpecError, match="accent"):
        run_generator("ore", 16, STONE, {}, np.random.default_rng(0))
    with pytest.raises(SpecError, match="base"):
        gen("ore", base="ore")
    with pytest.raises(SpecError, match="marble"):
        gen("ore", base="marble")
    with pytest.raises(SpecError, match="accent_ramp"):
        gen("ore", accent_ramp=7)
    with pytest.raises(SpecError, match=r"stone.*octaves"):
        gen("ore", base_params={"octaves": 0})


# --- CA7 (goldens) ---------------------------------------------------------------------------
def test_golden_stone(golden: object) -> None:
    golden("generators/stone_16", gen("stone", seed=42))  # type: ignore[operator]


def test_golden_ore(golden: object) -> None:
    golden("generators/ore_16", gen("ore", seed=42))  # type: ignore[operator]


def test_golden_stone_preview_sheet(golden: object) -> None:
    sheet = block_sheet({Face.ALL: gen("stone", seed=42)}, STONE)
    golden("preview/stone_generator_sheet", sheet)  # type: ignore[operator]


# --- edge cases ------------------------------------------------------------------------------
def test_crowded_texture_skips_clusters_without_room() -> None:
    labels = grow_clusters(8, 12, (8, 8), np.random.default_rng(0))
    placed = np.unique(labels[labels > 0])
    assert 0 < len(placed) < 12
    for c in placed:  # clusters never touch, even diagonally (wrapping)
        mask = labels == c
        others = (labels > 0) & ~mask
        near = mask.copy()
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                near |= np.roll(np.roll(mask, dy, 0), dx, 1)
        assert not np.any(near & others)


def test_generator_called_with_the_wrong_params_model() -> None:
    with pytest.raises(TypeError, match="StoneParams"):
        get_generator("stone")(16, ORE_PALETTE, OreParams(), np.random.default_rng(0))
