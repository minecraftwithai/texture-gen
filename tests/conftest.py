"""Project-wide pytest setup: golden (snapshot) image comparison.

Goldens live in ``tests/golden/<name>.png`` and are compared pixel by pixel. Refresh them with
``uv run pytest --update-golden``, and only after looking at the new image.
"""

from collections.abc import Callable
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from texture_gen.domain.types import RGBAImage

GOLDEN_ROOT = Path(__file__).parent / "golden"

type GoldenCheck = Callable[[str, RGBAImage], None]


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--update-golden",
        action="store_true",
        default=False,
        help="Rewrite the golden PNGs in tests/golden/ instead of comparing against them.",
    )


@pytest.fixture
def golden(request: pytest.FixtureRequest) -> GoldenCheck:
    """Compare an RGBA image with ``tests/golden/<name>.png`` (--update-golden rewrites it)."""
    update = bool(request.config.getoption("--update-golden"))

    def check(name: str, img: RGBAImage) -> None:
        path = GOLDEN_ROOT / f"{name}.png"
        if update:
            path.parent.mkdir(parents=True, exist_ok=True)
            Image.fromarray(img).save(path)
            return
        if not path.is_file():
            pytest.fail(f"missing golden {path}: review the image, then run with --update-golden")
        with Image.open(path) as stored:
            expected = np.asarray(stored.convert("RGBA"))
        assert img.shape == expected.shape, f"golden {name}: shape {img.shape} != {expected.shape}"
        diff = np.argwhere(np.any(img != expected, axis=-1))
        assert diff.size == 0, f"golden {name}: {len(diff)} pixels differ, first at {diff[0]}"

    return check
