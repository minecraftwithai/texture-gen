import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st

from fixtures.images import RED, object_on_canvas, solid
from texture_gen.core.preprocess.crop import autocrop, center_square, square_pad
from texture_gen.errors import ReferenceImageError


# --- CA2 -------------------------------------------------------------------------------------
def test_autocrop_then_square_pad() -> None:
    cropped = autocrop(object_on_canvas(512, width=100, height=40))
    assert cropped.shape == (40, 100, 4)
    assert np.all(cropped[..., 3] == 255)
    squared = square_pad(cropped)
    assert squared.shape == (100, 100, 4)
    assert np.all(squared[:30, :, 3] == 0)
    assert np.all(squared[30:70, :, 3] == 255)
    assert np.all(squared[70:, :, 3] == 0)


def test_autocrop_padding_ratio() -> None:
    cropped = autocrop(object_on_canvas(512, width=100, height=40), padding_ratio=0.1)
    assert cropped.shape == (60, 120, 4)
    assert np.all(cropped[:10, :, 3] == 0)
    assert np.all(cropped[10:50, 10:110, 3] == 255)


def test_autocrop_ignores_faint_alpha() -> None:
    img = object_on_canvas(64, width=10, height=10, top=5, left=5)
    img[60, 60] = (*RED, 100)  # below 128: not part of the subject
    assert autocrop(img).shape == (10, 10, 4)


def test_autocrop_of_empty_image_fails() -> None:
    with pytest.raises(ReferenceImageError, match="background"):
        autocrop(np.zeros((8, 8, 4), dtype=np.uint8))


@given(st.integers(1, 30), st.integers(1, 30))
def test_square_pad_is_square_and_keeps_content(height: int, width: int) -> None:
    img = solid(height, width, RED)
    out = square_pad(img)
    side = max(height, width)
    assert out.shape == (side, side, 4)
    assert int(np.count_nonzero(out[..., 3])) == height * width


def test_square_pad_of_square_is_a_copy() -> None:
    img = solid(5, 5, RED)
    out = square_pad(img)
    np.testing.assert_array_equal(out, img)
    assert out is not img


def test_center_square() -> None:
    img = np.zeros((60, 100, 4), dtype=np.uint8)
    img[:, 20:80] = (*RED, 255)
    out = center_square(img)
    assert out.shape == (60, 60, 4)
    assert np.all(out[..., 3] == 255)
