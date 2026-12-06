import numpy as np
from hypothesis import given, settings
from hypothesis import strategies as st
from hypothesis.extra.numpy import arrays
from scipy import ndimage

from fixtures.images import rgba_of
from texture_gen.core.postprocess import remove_orphans

STONE = ("#4a4a50", "#616167", "#79797e", "#8f8f93", "#a7a7aa")
FOUR_CONNECTED = ndimage.generate_binary_structure(2, 1)


def _orphans(img: np.ndarray) -> int:
    """Opaque pixels with no same-color 4-neighbor, plus opaque pixels with no opaque one."""
    count = 0
    height, width = img.shape[:2]
    for y in range(height):
        for x in range(width):
            if img[y, x, 3] == 0:
                continue
            same = False
            for dy, dx in ((-1, 0), (0, -1), (0, 1), (1, 0)):
                ny, nx = y + dy, x + dx
                if 0 <= ny < height and 0 <= nx < width and np.array_equal(img[ny, nx], img[y, x]):
                    same = True
            count += not same
    return count


def _salt_and_pepper(seed: int) -> tuple[np.ndarray, np.ndarray]:
    """Two big color regions with isolated pixels sprinkled in; returns (noisy, clean)."""
    clean = np.zeros((16, 16, 4), dtype=np.uint8)
    clean[:, :8] = rgba_of(STONE[1])
    clean[:, 8:] = rgba_of(STONE[3])
    noisy = clean.copy()
    rng = np.random.default_rng(seed)
    cells = rng.choice(16 * 16, size=40, replace=False)
    for cell in cells:
        y, x = divmod(int(cell), 16)
        if all(  # keep the salt pixels isolated from each other
            abs(y - (c // 16)) + abs(x - (c % 16)) > 2 for c in cells if c != cell
        ):
            noisy[y, x] = rgba_of(STONE[0] if rng.random() < 0.5 else STONE[4])
    return noisy, clean


# --- CA1 -------------------------------------------------------------------------------------
def test_removes_every_isolated_pixel_of_salt_and_pepper_noise() -> None:
    for seed in range(10):
        noisy, clean = _salt_and_pepper(seed)
        assert _orphans(noisy) > 0
        out = remove_orphans(noisy)
        assert _orphans(out) == 0
        np.testing.assert_array_equal(out, clean)


def test_regions_of_two_or_more_pixels_are_kept() -> None:
    img = np.zeros((6, 6, 4), dtype=np.uint8)
    img[...] = rgba_of(STONE[2])
    img[2, 2:4] = rgba_of(STONE[0])  # a 2-px region
    img[4, 0] = rgba_of(STONE[4])  # an orphan
    out = remove_orphans(img)
    np.testing.assert_array_equal(out[2, 2:4], img[2, 2:4])
    assert tuple(out[4, 0]) == rgba_of(STONE[2])


def test_min_size_widens_what_counts_as_orphan() -> None:
    img = np.zeros((6, 6, 4), dtype=np.uint8)
    img[...] = rgba_of(STONE[2])
    img[2, 2:4] = rgba_of(STONE[0])
    assert np.all(remove_orphans(img, min_size=2) == rgba_of(STONE[2]))


def test_alpha_isolated_pixel_removed_and_one_pixel_hole_filled() -> None:
    img = np.zeros((7, 7, 4), dtype=np.uint8)
    img[1:6, 1:4] = rgba_of(STONE[2])
    img[3, 2] = (0, 0, 0, 0)  # 1 px hole
    img[3, 6] = rgba_of(STONE[4])  # lonely opaque pixel
    out = remove_orphans(img)
    assert tuple(out[3, 2]) == rgba_of(STONE[2])
    assert tuple(out[3, 6]) == (0, 0, 0, 0)


def test_majority_neighbor_color_wins() -> None:
    img = np.zeros((3, 3, 4), dtype=np.uint8)
    img[...] = rgba_of(STONE[1])
    img[0, 1] = img[1, 0] = rgba_of(STONE[3])
    img[1, 2] = img[2, 1] = rgba_of(STONE[1])
    img[1, 1] = rgba_of(STONE[4])
    img[0, 1] = rgba_of(STONE[3])
    img[1, 0] = rgba_of(STONE[1])  # neighbors: 3 x STONE[1], 1 x STONE[3]
    assert tuple(remove_orphans(img)[1, 1]) == rgba_of(STONE[1])


def test_wrap_treats_opposite_borders_as_neighbors() -> None:
    img = np.zeros((4, 4, 4), dtype=np.uint8)
    img[...] = rgba_of(STONE[1])
    img[:, 3] = rgba_of(STONE[3])
    img[1, 0] = rgba_of(STONE[3])  # isolated, unless the right column wraps around
    assert tuple(remove_orphans(img)[1, 0]) == rgba_of(STONE[1])
    assert tuple(remove_orphans(img, wrap=True)[1, 0]) == rgba_of(STONE[3])


# --- CA6 -------------------------------------------------------------------------------------
_palette_images = arrays(np.uint8, st.tuples(st.integers(2, 10), st.integers(2, 10))).map(
    lambda levels: _from_levels(levels % 6)
)


def _from_levels(levels: np.ndarray) -> np.ndarray:
    """Level 5 is transparent, 0-4 are stone tones."""
    img = np.zeros((*levels.shape, 4), dtype=np.uint8)
    for level, hex_color in enumerate(STONE):
        img[levels == level] = rgba_of(hex_color)
    return img


@settings(max_examples=60, deadline=None)
@given(_palette_images, st.booleans())
def test_idempotent_and_shape_preserving(img: np.ndarray, wrap: bool) -> None:
    once = remove_orphans(img, wrap=wrap)
    assert once.shape == img.shape
    assert set(np.unique(once[..., 3]).tolist()) <= {0, 255}
    np.testing.assert_array_equal(remove_orphans(once, wrap=wrap), once)


@settings(max_examples=60, deadline=None)
@given(_palette_images)
def test_no_orphans_left_when_neighbors_exist(img: np.ndarray) -> None:
    out = remove_orphans(img)
    labels, _ = ndimage.label(out[..., 3] > 0, structure=FOUR_CONNECTED)
    sizes = np.bincount(labels.ravel())
    for y, x in np.argwhere(out[..., 3] > 0):
        if sizes[labels[y, x]] > 1:  # pixel has opaque neighbors
            same = [
                np.array_equal(out[y + dy, x + dx], out[y, x])
                for dy, dx in ((-1, 0), (0, -1), (0, 1), (1, 0))
                if 0 <= y + dy < out.shape[0] and 0 <= x + dx < out.shape[1]
            ]
            assert any(same)
