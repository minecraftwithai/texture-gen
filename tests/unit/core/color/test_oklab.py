import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st
from hypothesis.extra.numpy import arrays

from texture_gen.core.color.oklab import (
    color_to_oklab,
    delta_e,
    oklab_to_color,
    oklab_to_srgb,
    srgb_to_oklab,
)
from texture_gen.domain.color import Color


# --- CA1 -------------------------------------------------------------------------------------
@given(arrays(np.uint8, st.tuples(st.integers(1, 64), st.just(3))))
def test_roundtrip_error_is_at_most_one_per_channel(rgb: np.ndarray) -> None:
    back = oklab_to_srgb(srgb_to_oklab(rgb))
    restored = np.rint(back * 255.0).astype(np.int16)
    assert np.max(np.abs(restored - rgb.astype(np.int16))) <= 1


def test_float_input_matches_uint8_input() -> None:
    rgb = np.array([[12, 200, 77]], dtype=np.uint8)
    np.testing.assert_allclose(srgb_to_oklab(rgb), srgb_to_oklab(rgb / 255.0), atol=1e-6)


def test_outputs_are_float32_and_keep_shape() -> None:
    rgb = np.zeros((4, 5, 3), dtype=np.uint8)
    lab = srgb_to_oklab(rgb)
    assert lab.dtype == np.float32
    assert lab.shape == (4, 5, 3)
    assert oklab_to_srgb(lab).dtype == np.float32


@pytest.mark.parametrize(
    ("hex_", "expected"),
    [
        ("#ffffff", (1.0, 0.0, 0.0)),
        ("#000000", (0.0, 0.0, 0.0)),
        ("#ff0000", (0.62796, 0.22486, 0.12585)),
    ],
)
def test_reference_values(hex_: str, expected: tuple[float, float, float]) -> None:
    np.testing.assert_allclose(color_to_oklab(Color(hex_)), expected, atol=1e-4)


def test_oklab_to_srgb_clips_out_of_gamut() -> None:
    out = oklab_to_srgb(np.array([0.5, 0.4, 0.4], dtype=np.float32))
    assert np.all((out >= 0.0) & (out <= 1.0))


def test_delta_e_is_euclidean_and_broadcasts() -> None:
    a = np.array([[0.5, 0.0, 0.0], [0.5, 0.1, 0.0]], dtype=np.float32)
    b = np.array([0.5, 0.0, 0.0], dtype=np.float32)
    np.testing.assert_allclose(delta_e(a, b), [0.0, 0.1], atol=1e-6)


@given(st.tuples(st.integers(0, 255), st.integers(0, 255), st.integers(0, 255)))
def test_color_roundtrip(rgb: tuple[int, int, int]) -> None:
    color = Color.from_rgba(*rgb)
    assert oklab_to_color(color_to_oklab(color)) == color
