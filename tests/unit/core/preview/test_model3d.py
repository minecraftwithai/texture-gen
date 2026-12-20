"""SPEC-020 CA7: the model drawn in 3D."""

import numpy as np

from texture_gen.core.model import face_rects
from texture_gen.core.preview.model3d import FACE_LIGHT, VIEWS, model_views, render_model
from texture_gen.domain.model import CubeFace, CubeSpec, ModelSpec, PartSpec

CUBE = CubeSpec(origin=(-4, 0, -4), size=(8, 8, 8), uv=(0, 0))
MODEL = ModelSpec(texture_width=32, texture_height=16, parts=(PartSpec(name="box", cubes=(CUBE,)),))


def _atlas() -> np.ndarray:
    atlas = np.zeros((16, 32, 4), dtype=np.uint8)
    atlas[..., 3] = 255
    atlas[..., :3] = 90
    rects = face_rects(CUBE)
    for face, color in ((CubeFace.FRONT, (200, 0, 0)), (CubeFace.RIGHT, (0, 0, 200))):
        u, v, w, h = rects[face]
        atlas[v : v + h, u : u + w, :3] = color
    return atlas


def _center(img: np.ndarray) -> np.ndarray:
    h, w = img.shape[:2]
    return img[h // 2, w // 2]


def test_front_face_shows_in_front_view() -> None:
    front = render_model(_atlas(), MODEL, 0.0, 0.0, 4)
    assert tuple(_center(front)) == (round(200 * FACE_LIGHT[CubeFace.FRONT]), 0, 0, 255)


def test_right_face_shows_in_right_view() -> None:
    right = render_model(_atlas(), MODEL, 90.0, 0.0, 4)
    assert tuple(_center(right)[:3]) == (0, 0, round(200 * FACE_LIGHT[CubeFace.RIGHT]))


def test_mirror_puts_the_right_texture_on_the_left() -> None:
    mirrored = MODEL.model_copy(
        update={"parts": (PartSpec(name="box", cubes=(CUBE.model_copy(update={"mirror": True}),)),)}
    )
    left = render_model(_atlas(), mirrored, -90.0, 0.0, 4)
    assert tuple(_center(left)[:3]) == (0, 0, round(200 * FACE_LIGHT[CubeFace.LEFT]))


def test_size_background_and_determinism() -> None:
    first = render_model(_atlas(), MODEL, 35.0, 25.0, 3)
    assert np.array_equal(first, render_model(_atlas(), MODEL, 35.0, 25.0, 3))
    assert first[0, 0, 3] == 0
    front = render_model(_atlas(), MODEL, 0.0, 0.0, 4)
    assert abs(front.shape[0] - 8 * 4) <= 6


def test_transparent_texels_are_holes() -> None:
    atlas = _atlas()
    atlas[..., 3] = 0
    assert render_model(atlas, MODEL, 0.0, 0.0, 2).shape == (1, 1, 4)


def test_views_row() -> None:
    panels = model_views(_atlas(), MODEL)
    assert [p.label for p in panels] == [label for label, _, _ in VIEWS]
