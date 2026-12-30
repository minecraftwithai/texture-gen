"""Small made-up drawings and badly enlarged versions of them (SPEC-025)."""

import numpy as np

from texture_gen.domain.sprite import Sprite
from texture_gen.domain.types import RGBAImage

LEGEND = {"a": "#2a1618", "b": "#6a3f2d", "c": "#986242", "d": "#d2bbb0"}


def club(size: int = 24, rise: float = 1.0) -> Sprite:
    """A club from the bottom left, thicker at the tip; ``rise`` is the slope of its axis."""
    cells = np.full((int(size * rise) + 8, size + 6), ".", dtype="<U1")
    for x in range(size):
        thick = 1 + x // 7
        middle = cells.shape[0] - 5 - round(x * rise)
        for y in range(middle - thick, middle + thick + 1):
            edge = y in (middle - thick, middle + thick)
            cells[y, x + 3] = "a" if edge else "dcb"[(x * 7 + y * 5) % 3]
    filled = cells != "."
    rows, cols = filled.any(axis=1), filled.any(axis=0)
    cells = cells[rows][:, cols]
    return Sprite.model_validate(
        {"name": "club", "rows": ["".join(row) for row in cells], "legend": LEGEND}
    )


def pixels_of(sprite: Sprite) -> RGBAImage:
    img = np.zeros((sprite.height, sprite.width, 4), dtype=np.uint8)
    for y, row in enumerate(sprite.rows):
        for x, char in enumerate(row):
            if char != ".":
                img[y, x] = sprite.legend[char].rgba
    return img


def enlarged(  # noqa: PLR0913
    img: RGBAImage,
    cell: float,
    *,
    uneven: float = 0.0,
    noise: float = 0.0,
    margin: int = 40,
    background: int = 255,
    seed: int = 3,
) -> RGBAImage:
    """``img`` enlarged on a solid background, with uneven cells and color noise if asked."""
    rng = np.random.default_rng(seed)
    index = []
    for count in img.shape[:2]:
        lines = np.arange(count + 1) * float(cell)
        lines[1:-1] += rng.uniform(-uneven, uneven, count - 1) * cell
        sizes = np.diff(np.rint(lines).astype(int))
        index.append(np.repeat(np.arange(count), sizes))
    big = img[np.ix_(index[0], index[1])].astype(np.float64)
    out = np.full((big.shape[0] + 2 * margin, big.shape[1] + 2 * margin, 4), float(background))
    inside = out[margin:-margin, margin:-margin] if margin else out
    visible = big[..., 3] > 0
    inside[visible] = big[visible]
    out[..., :3] += rng.normal(0, noise, out[..., :3].shape)
    out[..., 3] = 255
    return np.clip(np.rint(out), 0, 255).astype(np.uint8)
