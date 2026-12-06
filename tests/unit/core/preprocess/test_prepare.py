from pathlib import Path

import numpy as np
import pytest

from fixtures.images import RED, red_circle_on_white, solid
from texture_gen.core.preprocess.prepare import prepare_reference
from texture_gen.domain.spec import ReferenceSpec
from texture_gen.domain.types import TextureKind
from texture_gen.errors import ReferenceImageError

REF = Path("ref.png")


def _ref(**kwargs: object) -> ReferenceSpec:
    return ReferenceSpec(path=REF, **kwargs)  # type: ignore[arg-type]


def test_item_removes_background_crops_and_squares() -> None:
    img = red_circle_on_white(64, 20.0)
    out = prepare_reference(img, _ref(), TextureKind.ITEM)
    assert out.shape[0] == out.shape[1]
    assert out.shape[0] <= 43  # the disc diameter, not the 64 px canvas
    assert set(np.unique(out[..., 3]).tolist()) == {0, 255}
    assert np.all(out[out[..., 3] == 255][:, :3] == RED)


def test_item_padding() -> None:
    img = red_circle_on_white(64, 20.0)
    tight = prepare_reference(img, _ref(), TextureKind.ITEM)
    padded = prepare_reference(img, _ref(padding=0.25), TextureKind.ITEM)
    assert padded.shape[0] > tight.shape[0]


def test_item_with_nothing_left_fails() -> None:
    with pytest.raises(ReferenceImageError):
        prepare_reference(solid(16, 16, (255, 255, 255)), _ref(), TextureKind.ITEM)


def test_block_keeps_the_whole_image_by_default() -> None:
    img = red_circle_on_white(64, 20.0)
    np.testing.assert_array_equal(prepare_reference(img, _ref(), TextureKind.BLOCK), img)


def test_block_center_crop() -> None:
    img = solid(40, 64, RED)
    assert prepare_reference(img, _ref(crop="center"), TextureKind.BLOCK).shape == (40, 40, 4)


def test_block_non_square_without_crop_is_padded() -> None:
    img = solid(40, 64, RED)
    assert prepare_reference(img, _ref(crop="none"), TextureKind.BLOCK).shape == (64, 64, 4)


def test_block_honors_an_explicit_background() -> None:
    img = red_circle_on_white(64, 20.0)
    out = prepare_reference(img, _ref(background="border_flood"), TextureKind.BLOCK)
    assert out[0, 0, 3] == 0
    assert out.shape == (64, 64, 4)


def test_item_crop_none_keeps_canvas_but_squares() -> None:
    img = red_circle_on_white(64, 20.0)
    out = prepare_reference(img, _ref(crop="none"), TextureKind.ITEM)
    assert out.shape == (64, 64, 4)
    assert out[0, 0, 3] == 0


def test_rembg_without_application_wiring_fails_clearly() -> None:
    with pytest.raises(ReferenceImageError, match="rembg"):
        prepare_reference(red_circle_on_white(8), _ref(background="rembg"), TextureKind.ITEM)


def test_item_center_crop() -> None:
    img = solid(40, 64, RED)
    assert prepare_reference(img, _ref(crop="center"), TextureKind.ITEM).shape == (40, 40, 4)
