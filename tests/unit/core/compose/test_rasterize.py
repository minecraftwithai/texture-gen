"""SPEC-018 CA2: shapes become pixel masks (pixel-center rule, no antialiasing)."""

import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st

from texture_gen.core.compose import rasterize
from texture_gen.domain.compose import Ellipse, Fill, Line, Pixels, Polygon, Rect


def test_fill_covers_the_canvas() -> None:
    assert rasterize(Fill(), 4, 6).all()


@given(
    x=st.integers(0, 10),
    y=st.integers(0, 10),
    w=st.integers(1, 6),
    h=st.integers(1, 6),
)
def test_rect_covers_exactly_its_pixels(x: int, y: int, w: int, h: int) -> None:
    mask = rasterize(Rect(x=x, y=y, width=w, height=h), 16, 16)
    assert mask.sum() == w * h
    assert mask[y : y + h, x : x + w].all()


def test_shapes_are_clipped_at_the_border() -> None:
    mask = rasterize(Rect(x=-2, y=14, width=6, height=6), 16, 16)
    assert mask.sum() == 4 * 2
    assert rasterize(Rect(x=20, y=20, width=2, height=2), 16, 16).sum() == 0


def test_ellipse_is_centered_and_symmetric() -> None:
    mask = rasterize(Ellipse(cx=8, cy=8, rx=5, ry=3), 16, 16)
    assert np.array_equal(mask, mask[:, ::-1])
    assert np.array_equal(mask, mask[::-1, :])
    assert abs(int(mask.sum()) - np.pi * 5 * 3) <= 6
    assert mask[8, 3] and not mask[8, 2]


def test_polygon_area_matches_the_analytic_one() -> None:
    triangle = Polygon(points=((0, 0), (16, 0), (0, 16)))
    mask = rasterize(triangle, 16, 16)
    assert abs(int(mask.sum()) - 128) <= 8
    assert mask[0, 0] and not mask[15, 15]
    assert np.array_equal(mask, rasterize(triangle, 16, 16))


def test_one_pixel_lines_through_pixel_centers() -> None:
    row = rasterize(Line(points=((0, 3), (15, 3))), 16, 16)
    assert row.sum() == 16
    assert row[3].all()
    diagonal = rasterize(Line(points=((1, 14), (14, 1))), 16, 16)
    assert diagonal.sum() == 14
    assert all(diagonal[15 - x, x] for x in range(1, 15))


def test_wide_lines_and_polylines() -> None:
    thick = rasterize(Line(points=((2, 8), (13, 8)), width=3), 16, 16)
    assert thick[7:10, 2:14].all()
    assert not thick[6].any()
    bend = rasterize(Line(points=((2, 2), (2, 10), (10, 10))), 16, 16)
    assert bend[2:11, 2].all()
    assert bend[10, 2:11].all()


def test_pixels_paint_only_their_points() -> None:
    mask = rasterize(Pixels(points=((0, 0), (3, 5), (40, 40))), 8, 8)
    assert mask.sum() == 2
    assert mask[0, 0]
    assert mask[5, 3]


@pytest.mark.parametrize("size", [(8, 8), (16, 32)])
def test_mask_shape_follows_the_canvas(size: tuple[int, int]) -> None:
    assert rasterize(Ellipse(cx=4, cy=4, rx=2, ry=2), *size).shape == size
