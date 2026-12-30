"""SPEC-024: the item in the player's hand."""

import numpy as np
import pytest

from texture_gen.core.preview.held import (
    EDGE_LIGHT,
    first_person,
    held_row,
    in_right_hand,
    item_samples,
    third_person,
)
from texture_gen.domain.hand import HandPose, HeldParent, ItemDisplay
from texture_gen.domain.types import RGBAImage

RED, BLUE = (200, 0, 0, 255), (0, 0, 200, 255)
POSES: tuple[HeldParent, ...] = ("handheld", "generated")


def rod(size: int = 16) -> RGBAImage:
    """A diagonal rod: blue handle at the bottom left, red tip at the top right."""
    img = np.zeros((16, 16, 4), dtype=np.uint8)
    for x in range(16):
        for dx in (0, 1):
            if x + dx < 16:
                img[15 - x, x + dx] = BLUE if x < 8 else RED
    return img.repeat(size // 16, axis=0).repeat(size // 16, axis=1)


def _where(img: RGBAImage, channel: int) -> tuple[float, float]:
    """Mean ``(row, column)`` of the saturated red (0) or blue (2) pixels."""
    rgb = img[..., :3].astype(int)
    mask = rgb[..., channel] - rgb.sum(axis=2) + rgb[..., channel] > 100
    rows, cols = np.nonzero(mask)
    assert len(rows) > 0
    return float(rows.mean()), float(cols.mean())


def test_the_item_is_one_pixel_thick_with_darker_edges() -> None:
    img = np.zeros((16, 16, 4), dtype=np.uint8)
    img[4, 4] = (200, 100, 50, 255)
    pts, colors = item_samples(img, 4)
    np.testing.assert_allclose(pts.min(axis=0), (4, 11, 7.5), atol=0.2)
    np.testing.assert_allclose(pts.max(axis=0), (5, 12, 8.5), atol=0.2)
    assert {tuple(c) for c in colors.tolist()} == {
        (200, 100, 50, 255),
        (*(round(v * EDGE_LIGHT) for v in (200, 100, 50)), 255),
    }


def test_edges_between_solid_pixels_are_not_drawn() -> None:
    img = np.full((16, 16, 4), 255, dtype=np.uint8)
    pts, colors = item_samples(img, 2)
    x, y = pts[colors[:, 0] < 255][:, :2].T
    assert np.all((x == 0) | (x == 16) | (y == 0) | (y == 16))


def test_a_tool_is_held_by_the_hand_and_points_forward_and_up() -> None:
    pts, colors = item_samples(rod(), 4)
    held = in_right_hand(pts, "handheld")
    handle, tip = held[colors[:, 2] > 0].mean(axis=0), held[colors[:, 0] > 0].mean(axis=0)
    # The right arm hangs at x 4..8 (Blockbench space, +x is the player's right).
    assert 4 < handle[0] < 8
    assert 8 < handle[1] < 16
    assert tip[2] < handle[2] - 4
    assert tip[1] > handle[1]


def test_side_view_shows_the_tip_in_front() -> None:
    img = third_person(rod(), "handheld", 90.0, 0.0)
    assert _where(img, 0)[1] > _where(img, 2)[1]


@pytest.mark.parametrize("pose", POSES)
def test_first_person_is_on_the_right_with_the_tip_up(pose: HeldParent) -> None:
    img = first_person(rod(), pose)
    height, width = img.shape[:2]
    tip, handle = _where(img, 0), _where(img, 2)
    assert tip[0] < handle[0]
    assert tip[1] > width / 2
    assert handle[1] > width / 2
    assert height / width == pytest.approx(9 / 16)


@pytest.mark.parametrize("pose", POSES)
def test_texture_size_does_not_change_the_size_in_the_hand(pose: HeldParent) -> None:
    small = first_person(rod(16), pose)
    large = first_person(rod(32), pose)
    assert np.mean(np.any(small != large, axis=2)) < 0.01


def test_tools_look_larger_than_other_items_in_third_person() -> None:
    pts, _ = item_samples(rod(), 2)
    spans = [np.linalg.norm(np.ptp(in_right_hand(pts, pose), axis=0)) for pose in POSES]
    assert spans[0] > spans[1] * 1.3


def test_the_row_is_repeatable() -> None:
    first, again = held_row(rod(), "handheld"), held_row(rod(), "handheld")
    assert [p.label for p in first] == ["1ST PERSON", "3RD SIDE", "3RD FRONT"]
    for a, b in zip(first, again, strict=True):
        np.testing.assert_array_equal(a.image, b.image)


STAFF = HandPose(thirdperson=ItemDisplay(rotation=(0, -90, 35), translation=(0, 3.5, 1), scale=1.6))


def test_a_larger_pose_shows_the_handle_behind_the_hand() -> None:
    pts, _ = item_samples(rod(), 2)
    back = {p: in_right_hand(pts, p)[:, 2].max() for p in ("handheld", STAFF)}
    # The arm's box ends at z = 2, plus its lean: well behind it only with the larger pose.
    assert back[STAFF] > 6 > back["handheld"]


def test_a_large_item_has_no_holes() -> None:
    solid = np.full((16, 16, 4), 255, dtype=np.uint8)
    img = third_person(solid, STAFF, 90.0, 0.0)
    white = np.all(img[..., :3] == 255, axis=2)
    padded = np.pad(white, 1)
    around = padded[:-2, 1:-1] & padded[2:, 1:-1] & padded[1:-1, :-2] & padded[1:-1, 2:]
    assert not np.any(around & ~white)


def test_a_custom_pose_falls_back_to_its_parent() -> None:
    np.testing.assert_array_equal(first_person(rod(), STAFF), first_person(rod(), "handheld"))
