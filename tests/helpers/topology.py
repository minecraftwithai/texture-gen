"""Connected components on a torus (textures that tile)."""

import numpy as np
from scipy import ndimage

EIGHT = np.ones((3, 3), dtype=bool)


def toroidal_components(mask: np.ndarray) -> int:
    """8-connected components of ``mask``, where opposite edges touch (the texture tiles)."""
    labels, count = ndimage.label(mask, structure=EIGHT)
    parent = list(range(count + 1))

    def find(a: int) -> int:
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    def union(a: int, b: int) -> None:
        if a and b:
            parent[find(a)] = find(b)

    h, w = mask.shape
    for x in range(w):  # top row touches bottom row (x-1, x, x+1 wrap)
        for dx in (-1, 0, 1):
            union(int(labels[0, x]), int(labels[h - 1, (x + dx) % w]))
    for y in range(h):  # left column touches right column
        for dy in (-1, 0, 1):
            union(int(labels[y, 0]), int(labels[(y + dy) % h, w - 1]))
    return len({find(i) for i in range(1, count + 1)})
