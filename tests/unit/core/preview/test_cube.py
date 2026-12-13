"""iso_cube (SPEC-009): size, faces and CA4 (relative intensities)."""

import numpy as np
import pytest

from fixtures.images import solid
from texture_gen.core.preview import SHEET_BG, iso_cube
from texture_gen.errors import GenerationError

GRAY = (180, 180, 180)


def _centers(n: int, s: int) -> dict[str, tuple[int, int]]:
    """(y, x) of the middle of each visible face of a cube of face size n and scale s."""
    return {
        "top": (n * s, 2 * n * s),
        "left": (5 * n * s // 2, n * s),
        "right": (5 * n * s // 2, 3 * n * s),
    }


@pytest.mark.parametrize(("n", "s"), [(16, 1), (16, 4), (8, 2), (32, 2)])
def test_cube_size(n: int, s: int) -> None:
    face = solid(n, n, GRAY)
    out = iso_cube(face, face, scale=s)
    assert out.shape == (4 * n * s, 4 * n * s, 4)
    assert np.all(out[..., 3] == 255)


# --- CA4 -------------------------------------------------------------------------------------
@pytest.mark.parametrize("s", [1, 4])
def test_face_intensities_follow_the_game(s: int) -> None:
    face = solid(16, 16, GRAY)
    out = iso_cube(face, face, scale=s).astype(float)
    c = _centers(16, s)
    top = out[c["top"]][:3].mean()
    assert top == pytest.approx(180, abs=1)
    assert out[c["left"]][:3].mean() / top == pytest.approx(0.8, abs=0.02)
    assert out[c["right"]][:3].mean() / top == pytest.approx(0.6, abs=0.02)


def test_mean_intensity_over_each_face() -> None:
    top, side = solid(16, 16, (200, 0, 0)), solid(16, 16, (0, 200, 0))
    front = solid(16, 16, (0, 0, 200))
    out = iso_cube(top, side, front, scale=2)
    reds = out[np.all(out[..., 1:3] == 0, axis=-1) & (out[..., 0] > 0)]
    greens = out[(out[..., 0] == 0) & (out[..., 2] == 0) & (out[..., 1] > 0)]
    blues = out[np.all(out[..., :2] == 0, axis=-1) & (out[..., 2] > 0)]
    assert reds[:, 0].mean() == pytest.approx(200, rel=0.02)
    assert blues[:, 2].mean() / 200 == pytest.approx(0.8, abs=0.02)
    assert greens[:, 1].mean() / 200 == pytest.approx(0.6, abs=0.02)
    # each face is a parallelogram of area 4·(n·s)²: the cube covers 3/4 of its square
    for pixels in (reds, greens, blues):
        assert len(pixels) == pytest.approx(4 * 32 * 32, rel=0.05)


def test_left_face_uses_side_without_front() -> None:
    top, side = solid(8, 8, (200, 0, 0)), solid(8, 8, (0, 200, 0))
    out = iso_cube(top, side)
    c = _centers(8, 1)
    assert tuple(out[c["left"]][:3]) == (0, 160, 0)
    assert tuple(out[c["right"]][:3]) == (0, 120, 0)


def test_texels_map_with_nearest_and_no_new_colors() -> None:
    rng = np.random.default_rng(3)
    faces = [rng.integers(0, 4, (8, 8, 4), dtype=np.uint8) * 60 for _ in range(3)]
    for f in faces:
        f[..., 3] = 255
    out = iso_cube(*faces, scale=3)
    expected: set[tuple[int, ...]] = {tuple(SHEET_BG)}
    for face, k in zip(faces, (1.0, 0.6, 0.8), strict=True):
        shaded = np.rint(face[..., :3].astype(float) * k).astype(int)
        expected |= {tuple(px) for px in shaded.reshape(-1, 3)}
    assert {tuple(px) for px in out[..., :3].reshape(-1, 3).tolist()} <= expected


def test_top_texture_orientation() -> None:
    """The top-left texel of the top face sits at the cube's top vertex."""
    top = solid(8, 8, (100, 100, 100))
    top[0, 0, :3] = (250, 10, 10)
    out = iso_cube(top, solid(8, 8, GRAY), scale=2)
    assert tuple(out[1, 32, :3]) == (250, 10, 10)


def test_outside_the_cube_is_background() -> None:
    face = solid(8, 8, GRAY)
    out = iso_cube(face, face, scale=1)
    for y, x in [(0, 0), (0, 31), (31, 0), (31, 31)]:
        assert tuple(out[y, x, :3]) == tuple(SHEET_BG)


def test_faces_must_match() -> None:
    with pytest.raises(GenerationError, match="same"):
        iso_cube(solid(16, 16, GRAY), solid(8, 8, GRAY))
    with pytest.raises(GenerationError, match="square"):
        iso_cube(solid(8, 4, GRAY), solid(8, 4, GRAY))
    with pytest.raises(GenerationError, match="scale"):
        iso_cube(solid(8, 8, GRAY), solid(8, 8, GRAY), scale=0)
