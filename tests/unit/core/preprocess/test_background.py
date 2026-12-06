import numpy as np
import pytest

from fixtures.images import RED, distance_from_center, red_circle_on_white, solid
from texture_gen.core.preprocess import background
from texture_gen.core.preprocess.background import (
    AlphaRemover,
    AutoRemover,
    BorderFloodRemover,
    NoopRemover,
    get_remover,
    list_removers,
    register_remover,
)
from texture_gen.domain.types import RGBAImage
from texture_gen.errors import ReferenceImageError

SIZE, RADIUS = 64, 20.0


def _assert_only_circle_kept(out: RGBAImage) -> None:
    dist = distance_from_center(SIZE)
    assert np.all(out[dist > RADIUS + 1, 3] == 0)
    assert np.all(out[dist < RADIUS - 1, 3] == 255)


# --- CA1 -------------------------------------------------------------------------------------
@pytest.mark.parametrize("remover", [BorderFloodRemover(), AutoRemover()])
def test_plain_white_background_is_removed(remover: background.BackgroundRemover) -> None:
    _assert_only_circle_kept(remover(red_circle_on_white(SIZE, RADIUS)))


def test_slightly_noisy_background_is_removed() -> None:
    _assert_only_circle_kept(BorderFloodRemover()(red_circle_on_white(SIZE, RADIUS, noise=6)))


def test_flood_does_not_remove_background_colored_pixels_inside_the_object() -> None:
    img = red_circle_on_white(SIZE, RADIUS)
    img[30:34, 30:34, :3] = 255  # white highlight, enclosed by red
    out = BorderFloodRemover()(img)
    assert np.all(out[30:34, 30:34, 3] == 255)


def test_flood_keeps_rgb_and_input_untouched() -> None:
    img = red_circle_on_white(SIZE, RADIUS)
    original = img.copy()
    out = BorderFloodRemover()(img)
    np.testing.assert_array_equal(img, original)
    np.testing.assert_array_equal(out[..., :3], img[..., :3])


def test_tolerance_controls_what_counts_as_background() -> None:
    img = solid(8, 8, (255, 255, 255))
    img[:, 4:, :3] = (235, 235, 235)  # light grey half, touching the border
    assert np.all(BorderFloodRemover(tol=0.2)(img)[..., 3] == 0)
    assert np.all(BorderFloodRemover(tol=0.01)(img)[:, 4:, 3] == 255)


def test_alpha_remover_keeps_existing_alpha() -> None:
    img = red_circle_on_white(SIZE, RADIUS)
    img[:5, :, 3] = 0
    np.testing.assert_array_equal(AlphaRemover()(img), img)


def test_noop_returns_a_copy() -> None:
    img = red_circle_on_white(8)
    out = NoopRemover()(img)
    np.testing.assert_array_equal(out, img)
    assert out is not img


def test_auto_uses_alpha_when_transparency_is_significant() -> None:
    img = solid(10, 10, (255, 255, 255))
    img[0, :, 3] = 0  # 10% transparent: alpha wins, white stays
    np.testing.assert_array_equal(AutoRemover()(img), img)


def test_auto_falls_back_to_border_flood_with_negligible_transparency() -> None:
    img = red_circle_on_white(SIZE, RADIUS)
    img[0, 0, 3] = 0  # 1 px of 4096 < 1%
    _assert_only_circle_kept(AutoRemover()(img))


def test_already_transparent_pixels_count_as_background() -> None:
    img = solid(6, 6, RED)
    img[:, :2, 3] = 0
    out = BorderFloodRemover()(img)
    assert np.all(out[:, :2, 3] == 0)


def test_fully_transparent_border_keeps_the_opaque_inside() -> None:
    img = solid(6, 6, RED)
    img[0, :, 3] = img[-1, :, 3] = img[:, 0, 3] = img[:, -1, 3] = 0
    out = BorderFloodRemover()(img)
    assert np.all(out[1:-1, 1:-1, 3] == 255)


# --- registry --------------------------------------------------------------------------------
def test_builtin_removers_are_registered() -> None:
    assert {"none", "alpha", "border_flood", "auto"} <= set(list_removers())
    assert isinstance(get_remover("border_flood", tol=0.1), BorderFloodRemover)


def test_rembg_is_not_available_in_core() -> None:
    with pytest.raises(ReferenceImageError, match="border_flood"):
        get_remover("rembg")


def test_unknown_remover_lists_the_available_ones() -> None:
    with pytest.raises(ReferenceImageError, match="auto"):
        get_remover("magic")


def test_register_remover(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(background, "_REMOVERS", dict(background._REMOVERS))

    @register_remover("test_custom")
    class Custom(NoopRemover):
        pass

    assert isinstance(get_remover("test_custom"), Custom)
    with pytest.raises(ValueError, match="already registered"):
        register_remover("test_custom")
