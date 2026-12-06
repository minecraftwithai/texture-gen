import numpy as np
from hypothesis import given
from hypothesis import strategies as st
from hypothesis.extra.numpy import arrays

from texture_gen.core.preprocess.normalize import clean_fringe


@given(arrays(np.uint8, st.tuples(st.integers(1, 10), st.integers(1, 10), st.just(4))))
def test_alpha_becomes_binary_and_transparent_rgb_is_zero(img: np.ndarray) -> None:
    out = clean_fringe(img)
    opaque = img[..., 3] >= 128
    np.testing.assert_array_equal(out[..., 3], np.where(opaque, 255, 0))
    assert np.all(out[~opaque] == 0)
    np.testing.assert_array_equal(out[opaque][:, :3], img[opaque][:, :3])


def test_custom_threshold() -> None:
    img = np.array([[[10, 20, 30, 60], [10, 20, 30, 40]]], dtype=np.uint8)
    assert clean_fringe(img, threshold=50)[..., 3].tolist() == [[255, 0]]
