import numpy as np
import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st
from hypothesis.extra.numpy import arrays
from scipy import ndimage

from fixtures.images import RED, diagonal_line, solid, synthetic_sword
from helpers.color import opaque_rgb, rgb_set
from texture_gen.core.color.presets import get_preset
from texture_gen.core.downscale import get_downscaler
from texture_gen.domain.color import Color, Palette

STRATEGIES = ["nearest", "box", "mode", "edge_aware"]
EIGHT_CONNECTED = np.ones((3, 3), dtype=bool)

PALETTE = Palette(
    ramps=(
        *get_preset("vanilla_iron").ramps,
        *get_preset("vanilla_gold").ramps,
        *get_preset("vanilla_wood_oak").ramps,
        (Color("#2a2633"),),
    )
)


def _pattern(height: int, width: int) -> np.ndarray:
    """Cheap deterministic image with colors, edges and transparent stripes."""
    yy, xx = np.indices((height, width))
    img = np.empty((height, width, 4), dtype=np.uint8)
    img[..., 0] = (xx * 7) % 256
    img[..., 1] = (yy * 5) % 256
    img[..., 2] = ((xx + yy) * 3) % 256
    img[..., 3] = np.where((xx // 37 + yy // 53) % 3 == 0, 0, 255)
    return img


def _components(img: np.ndarray) -> int:
    _, count = ndimage.label(img[..., 3] > 0, structure=EIGHT_CONNECTED)
    return int(count)


# --- CA1 + CA5 -------------------------------------------------------------------------------
@pytest.mark.parametrize("name", STRATEGIES)
@settings(max_examples=12, deadline=None)
@given(height=st.integers(17, 1024), width=st.integers(17, 1024))
@example(height=4096, width=4096)
@example(height=17, width=4096)
def test_output_shape_dtype_and_binary_alpha(name: str, height: int, width: int) -> None:
    out = get_downscaler(name)(_pattern(height, width), 16)
    assert out.shape == (16, 16, 4)
    assert out.dtype == np.uint8
    assert set(np.unique(out[..., 3]).tolist()) <= {0, 255}
    assert np.all(out[out[..., 3] == 0] == 0)


@pytest.mark.parametrize("name", STRATEGIES)
@pytest.mark.parametrize("size", [32, 64])
def test_larger_sizes(name: str, size: int) -> None:
    out = get_downscaler(name)(_pattern(700, 500), size)
    assert out.shape == (size, size, 4)


# --- CA2 -------------------------------------------------------------------------------------
@pytest.mark.parametrize("name", ["mode", "edge_aware"])
@settings(max_examples=15, deadline=None)
@given(
    arrays(np.uint8, (16, 16, 3)),
    arrays(np.bool_, (16, 16)),
)
def test_nearest_upscaled_pixel_art_comes_back_identical(
    name: str, rgb: np.ndarray, opaque: np.ndarray
) -> None:
    art = np.zeros((16, 16, 4), dtype=np.uint8)
    art[opaque, :3] = rgb[opaque]
    art[opaque, 3] = 255
    big = np.repeat(np.repeat(art, 64, axis=0), 64, axis=1)
    np.testing.assert_array_equal(get_downscaler(name)(big, 16), art)


# --- CA3 -------------------------------------------------------------------------------------
@pytest.mark.parametrize("width", [64.0, 32.0])
@pytest.mark.parametrize("offset", [0.0, 16.0, 24.0, 32.0, 45.0, 56.0])
def test_thin_diagonal_stays_connected_with_edge_aware(width: float, offset: float) -> None:
    line = diagonal_line(1024, width=width, offset=offset)
    assert _components(get_downscaler("edge_aware")(line, 16)) == 1


@pytest.mark.parametrize("offset", [0.0, 16.0, 24.0, 32.0, 45.0, 56.0])
def test_box_keeps_a_grid_diagonal_of_one_sixteenth(offset: float) -> None:
    """Documents CA3 ("may break with box"): at 1/16 of the width, box does not break it.

    On a straight 45-degree diagonal aligned with the 16x16 grid, a 64 px band covers at least
    half of the cells it crosses, so ``box`` (mean alpha >= 128) also keeps it 8-connected.
    """
    line = diagonal_line(1024, width=64.0, offset=offset)
    assert _components(get_downscaler("box")(line, 16)) == 1


def test_box_loses_a_thinner_diagonal_that_edge_aware_keeps() -> None:
    """Documents CA3: where box fails, it does not fragment the line, it drops it entirely.

    A 32 px band (1/32 of the width) passing between cell centers covers under half of every
    cell, so ``box`` (and ``mode``) keep nothing; ``edge_aware`` keeps cells with >= 1/3 coverage.
    """
    line = diagonal_line(1024, width=32.0, offset=32.0)
    boxed = get_downscaler("box")(line, 16)
    edged = get_downscaler("edge_aware")(line, 16)
    assert np.count_nonzero(boxed[..., 3]) == 0
    assert np.count_nonzero(get_downscaler("mode")(line, 16)[..., 3]) == 0
    assert _components(edged) == 1


# --- CA4 -------------------------------------------------------------------------------------
@pytest.mark.parametrize("name", STRATEGIES)
@settings(max_examples=10, deadline=None)
@given(arrays(np.uint8, st.tuples(st.integers(16, 80), st.integers(16, 80), st.just(4))))
def test_with_palette_every_pixel_is_in_the_palette(name: str, img: np.ndarray) -> None:
    out = get_downscaler(name)(img, 16, PALETTE)
    assert opaque_rgb(out) <= rgb_set(PALETTE.colors)
    assert set(np.unique(out[..., 3]).tolist()) <= {0, 255}


# --- behavior --------------------------------------------------------------------------------
def test_mode_transparency_wins_above_half() -> None:
    img = solid(32, 32, RED)  # 2x2 px cells
    img[:, :, 3] = 0
    img[:16, :, 3] = 255  # cell rows 0-7: 100% opaque
    img[16:, ::2, 3] = 255  # cell rows 9-15: exactly 50% opaque, transparency does not win
    img[16:18, 1::2, 3] = 0
    img[17, :, 3] = 0  # cell row 8: 25% opaque, transparency wins
    out = get_downscaler("mode")(img, 16)
    assert np.all(out[:8, :, 3] == 255)
    assert np.all(out[8, :, 3] == 0)
    assert np.all(out[9:, :, 3] == 255)


def test_edge_aware_keeps_cells_with_a_third_of_coverage() -> None:
    img = np.zeros((48, 48, 4), dtype=np.uint8)
    img[:, :1] = (*RED, 255)  # 1 of 3 columns in the first column of cells: 33%
    assert np.all(get_downscaler("edge_aware")(img, 16)[:, 0, 3] == 255)
    assert np.all(get_downscaler("mode")(img, 16)[:, 0, 3] == 0)


def test_edge_aware_prefers_the_outline_color() -> None:
    cell = 8
    img = np.zeros((16 * cell, 16 * cell, 4), dtype=np.uint8)
    img[:, :, :3] = (170, 176, 190)
    img[:, :, 3] = 255
    img[:, : 3 * cell + 3, 3] = 0  # transparent left part; the cell column 3 is mostly steel
    img[:, 3 * cell + 3 : 3 * cell + 5, :3] = (38, 34, 48)  # 2 px dark outline on the silhouette
    edged = get_downscaler("edge_aware")(img, 16)
    moded = get_downscaler("mode")(img, 16)
    assert tuple(edged[5, 3, :3]) == (38, 34, 48)
    assert tuple(moded[5, 3, :3]) == (170, 176, 190)


def test_edge_aware_keeps_the_color_of_a_thin_outlined_part() -> None:
    """A one-cell-wide gold bar with a 3 px outline on each side stays gold, not outline.

    Edges (outer and inner outline columns, the gold columns next to the outline) get 4 votes, but
    the 24 plain gold columns still outvote the 6 outline columns.
    """
    cell = 32
    img = np.zeros((16 * cell, 16 * cell, 4), dtype=np.uint8)
    left = 5 * cell
    img[:, left : left + cell] = (204, 152, 52, 255)
    img[:, left : left + 3, :3] = (38, 34, 48)
    img[:, left + cell - 3 : left + cell, :3] = (38, 34, 48)
    out = get_downscaler("edge_aware")(img, 16)
    assert np.all(out[:, 5, 3] == 255)
    assert tuple(out[8, 5, :3]) == (204, 152, 52)


def test_box_averages_in_oklab_and_ignores_transparent_pixels() -> None:
    img = np.zeros((2, 2, 4), dtype=np.uint8)
    img[0, 0] = (255, 0, 0, 255)
    img[0, 1] = (255, 0, 0, 255)
    img[1, 0] = (255, 0, 0, 255)
    img[1, 1] = (0, 0, 255, 0)
    out = get_downscaler("box")(img, 1)
    assert tuple(out[0, 0]) == (255, 0, 0, 255)


def test_nearest_samples_the_cell_center() -> None:
    img = np.zeros((3, 3, 4), dtype=np.uint8)
    img[1, 1] = (*RED, 255)
    assert tuple(get_downscaler("nearest")(img, 1)[0, 0]) == (*RED, 255)


def test_non_square_input() -> None:
    out = get_downscaler("mode")(solid(40, 100, RED), 16)
    assert out.shape == (16, 16, 4)
    assert np.all(out[..., 3] == 255)


@pytest.mark.parametrize("name", STRATEGIES)
def test_deterministic(name: str) -> None:
    img = _pattern(300, 300)
    np.testing.assert_array_equal(get_downscaler(name)(img, 16), get_downscaler(name)(img, 16))


# --- golden ----------------------------------------------------------------------------------
@pytest.fixture(scope="module")
def sword() -> np.ndarray:
    return synthetic_sword(1024)


@pytest.mark.parametrize("name", STRATEGIES)
@pytest.mark.parametrize("with_palette", [False, True], ids=["free", "palette"])
def test_golden_synthetic_sword(
    golden: object, sword: np.ndarray, name: str, with_palette: bool
) -> None:
    out = get_downscaler(name)(sword, 16, PALETTE if with_palette else None)
    suffix = "_palette" if with_palette else ""
    golden(f"downscale/sword_{name}{suffix}", out)  # type: ignore[operator]
