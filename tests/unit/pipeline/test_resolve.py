"""``resolve_spec``: every 'auto' becomes a concrete value (SPEC-011)."""

from pathlib import Path

import pytest

from helpers.specs import block_reference_spec, block_spec, item_reference_spec
from texture_gen.errors import SpecError
from texture_gen.pipeline.resolve import resolve_spec


def test_item_defaults(tmp_path: Path) -> None:
    spec = resolve_spec(item_reference_spec(tmp_path / "sword.png"))
    assert spec.post.tiling == "none"
    assert spec.post.outline == "darken_base"
    assert spec.downscale.method == "edge_aware"
    assert spec.palette.max_colors == 6


def test_item_without_preserve_edges_uses_mode(tmp_path: Path) -> None:
    spec = resolve_spec(
        item_reference_spec(tmp_path / "s.png", downscale={"preserve_edges": False})
    )
    assert spec.downscale.method == "mode"


def test_block_defaults(tmp_path: Path) -> None:
    spec = resolve_spec(block_reference_spec(tmp_path / "b.png"))
    assert spec.post.tiling == "seamless"
    assert spec.post.outline == "none"
    assert spec.downscale.method == "box"
    assert spec.palette.max_colors == 8


def test_explicit_values_are_kept(tmp_path: Path) -> None:
    spec = resolve_spec(
        item_reference_spec(
            tmp_path / "s.png",
            downscale={"method": "nearest", "preserve_edges": False},
            post={"tiling": "seamless", "outline": "none"},
            palette={"extract": True, "max_colors": 12},
        )
    )
    assert spec.downscale.method == "nearest"
    assert spec.post.tiling == "seamless"
    assert spec.post.outline == "none"
    assert spec.palette.max_colors == 12


def test_max_colors_stays_null_without_extract() -> None:
    assert resolve_spec(block_spec()).palette.max_colors is None


def test_reference_path_becomes_absolute(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    spec = resolve_spec(item_reference_spec(Path("refs/sword.png")))
    assert spec.reference is not None
    assert spec.reference.path == tmp_path / "refs" / "sword.png"
    assert spec.reference.crop == "auto"
    assert spec.reference.background == "auto"


def test_resolution_is_idempotent(tmp_path: Path) -> None:
    for spec in (
        block_spec(),
        item_reference_spec(tmp_path / "s.png"),
        block_reference_spec(tmp_path / "b.png"),
    ):
        once = resolve_spec(spec)
        assert resolve_spec(once) == once


def test_unknown_downscaler_is_a_spec_error(tmp_path: Path) -> None:
    with pytest.raises(SpecError, match=r"unknown downscale method 'sharp'.*edge_aware"):
        resolve_spec(item_reference_spec(tmp_path / "s.png", downscale={"method": "sharp"}))
