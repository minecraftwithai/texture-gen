import numpy as np
import pytest

from fixtures.images import RED, solid
from texture_gen.core import downscale
from texture_gen.core.downscale import base
from texture_gen.core.downscale.base import (
    cell_edges,
    default_method,
    get_downscaler,
    list_downscalers,
    register_downscaler,
)
from texture_gen.domain.color import Palette
from texture_gen.domain.types import RGBAImage, TextureKind
from texture_gen.errors import ReferenceImageError, SpecError

STRATEGIES = ["nearest", "box", "mode", "edge_aware"]


def test_builtin_strategies_are_registered() -> None:
    assert set(STRATEGIES) <= set(list_downscalers())
    assert list_downscalers() == sorted(list_downscalers())
    assert downscale.get_downscaler is get_downscaler


# --- CA6 -------------------------------------------------------------------------------------
def test_unknown_name_lists_the_options() -> None:
    with pytest.raises(SpecError, match="edge_aware") as excinfo:
        get_downscaler("bilinear")
    assert "downscale.method" in str(excinfo.value)


def test_default_method_per_kind() -> None:
    assert default_method(TextureKind.ITEM) == "edge_aware"
    assert default_method(TextureKind.BLOCK) == "box"


def test_register_downscaler(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(base, "_DOWNSCALERS", dict(base._DOWNSCALERS))

    @register_downscaler("test_custom")
    def custom(img: RGBAImage, size: int, palette: Palette | None = None) -> RGBAImage:
        return np.zeros((size, size, 4), dtype=np.uint8)

    assert get_downscaler("test_custom") is custom
    with pytest.raises(ValueError, match="already registered"):
        register_downscaler("test_custom")


@pytest.mark.parametrize(("n", "size"), [(16, 16), (17, 16), (1024, 16), (1000, 64), (4096, 32)])
def test_cell_edges_cover_the_axis_without_empty_cells(n: int, size: int) -> None:
    edges = cell_edges(n, size)
    assert edges[0] == 0
    assert edges[-1] == n
    assert len(edges) == size + 1
    assert np.all(np.diff(edges) >= 1)


@pytest.mark.parametrize("name", STRATEGIES)
def test_input_smaller_than_size_fails_clearly(name: str) -> None:
    with pytest.raises(ReferenceImageError, match="at least 16"):
        get_downscaler(name)(solid(15, 40, RED), 16)


@pytest.mark.parametrize("name", STRATEGIES)
def test_size_must_be_positive(name: str) -> None:
    with pytest.raises(ValueError, match="size"):
        get_downscaler(name)(solid(4, 4, RED), 0)
