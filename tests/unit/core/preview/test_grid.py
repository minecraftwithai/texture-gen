"""pixel_grid_overlay (SPEC-009): CA3 (coordinates) and grid lines."""

import numpy as np
import pytest

from fixtures.images import solid
from texture_gen.core.preview import LABEL_COLOR, SHEET_BG, pixel_grid_overlay, render_text
from texture_gen.errors import GenerationError


def _label_mask(region: np.ndarray) -> np.ndarray:
    return np.all(region[..., :3] == LABEL_COLOR, axis=-1)


def _crop(mask: np.ndarray) -> tuple[np.ndarray, float, float]:
    """Bounding-box crop of ``mask`` and the box center (y, x)."""
    ys, xs = np.nonzero(mask)
    crop = mask[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1]
    return crop, (ys.min() + ys.max()) / 2, (xs.min() + xs.max()) / 2


def _split(out: np.ndarray, n: int, factor: int) -> tuple[int, int]:
    """Top and left margins of the overlay."""
    return out.shape[0] - n * factor, out.shape[1] - n * factor


def _glyph(text: str, scale: int) -> np.ndarray:
    return render_text(text, scale)[..., 3] == 255


# --- CA3 -------------------------------------------------------------------------------------
@pytest.mark.parametrize("k", [0, 15])
def test_column_and_row_labels_sit_on_their_cells(k: int) -> None:
    out = pixel_grid_overlay(solid(16, 16, (90, 120, 60)), 16)
    top, left = _split(out, 16, 16)
    assert top > 0 and left > 0

    column = _label_mask(out[:top, left + k * 16 : left + (k + 1) * 16])
    crop, _, cx = _crop(column)
    np.testing.assert_array_equal(crop, _glyph(str(k), 2))
    assert cx == pytest.approx(7.5, abs=1)

    row = _label_mask(out[top + k * 16 : top + (k + 1) * 16, :left])
    crop, cy, _ = _crop(row)
    np.testing.assert_array_equal(crop, _glyph(str(k), 2))
    assert cy == pytest.approx(7.5, abs=1)


def test_every_index_is_labeled_at_16x() -> None:
    out = pixel_grid_overlay(solid(16, 16, (90, 120, 60)), 16)
    top, left = _split(out, 16, 16)
    for k in range(16):
        crop, _, _ = _crop(_label_mask(out[:top, left + k * 16 : left + (k + 1) * 16]))
        np.testing.assert_array_equal(crop, _glyph(str(k), 2))


def test_small_cells_label_a_subset_that_includes_zero() -> None:
    out = pixel_grid_overlay(solid(64, 64, (90, 120, 60)), 4)
    top, left = _split(out, 64, 4)
    # "63" is 7 px wide at scale 1: only every 2nd cell (8 px) gets a label, centered on it
    crop, _, cx = _crop(_label_mask(out[:top, left : left + 6]))
    np.testing.assert_array_equal(crop, _glyph("0", 1))
    assert cx == pytest.approx(1.5, abs=1)
    crop, _, _ = _crop(_label_mask(out[:top, left + 6 : left + 14]))
    np.testing.assert_array_equal(crop, _glyph("2", 1))


def test_margins_are_sheet_background_except_labels() -> None:
    out = pixel_grid_overlay(solid(16, 16, (90, 120, 60)), 16)
    top, left = _split(out, 16, 16)
    margin = np.concatenate([out[:top].reshape(-1, 4), out[top:, :left].reshape(-1, 4)])
    colors = {tuple(px[:3]) for px in margin.tolist()}
    assert colors == {tuple(SHEET_BG), tuple(LABEL_COLOR)}


# --- grid lines ------------------------------------------------------------------------------
@pytest.mark.parametrize(("rgb", "brighter"), [((30, 30, 40), True), ((220, 220, 200), False)])
def test_grid_lines_contrast_with_the_texel(rgb: tuple[int, int, int], brighter: bool) -> None:
    out = pixel_grid_overlay(solid(4, 4, rgb), 8)
    top, left = _split(out, 4, 8)
    body = out[top:, left:].astype(int)
    line, inside = body[8, 12, :3], body[12, 12, :3]
    assert tuple(inside) == rgb
    assert bool(line.sum() > inside.sum()) is brighter
    assert tuple(body[12, 8, :3]) == tuple(line)


def test_overlay_body_keeps_the_texture_outside_lines() -> None:
    rng = np.random.default_rng(0)
    img = rng.integers(0, 256, (16, 16, 4), dtype=np.uint8)
    img[..., 3] = 255
    out = pixel_grid_overlay(img, 16)
    top, left = _split(out, 16, 16)
    body = out[top:, left:]
    np.testing.assert_array_equal(body[1::16, 1::16, :3], img[..., :3])


def test_no_lines_on_tiny_cells() -> None:
    img = solid(8, 8, (90, 120, 60))
    out = pixel_grid_overlay(img, 2)
    top, left = _split(out, 8, 2)
    assert np.all(out[top:, left:, :3] == (90, 120, 60))


def test_overlay_rejects_bad_factor() -> None:
    with pytest.raises(GenerationError, match="factor"):
        pixel_grid_overlay(solid(4, 4, (1, 2, 3)), 0)
