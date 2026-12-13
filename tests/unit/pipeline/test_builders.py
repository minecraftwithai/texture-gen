"""``build_pipeline``: stage list per (mode, kind) and the stages' behavior (SPEC-011)."""

from collections.abc import Callable
from pathlib import Path

import numpy as np
import pytest

from fixtures.images import smooth_noise_block, synthetic_sword
from helpers.specs import block_reference_spec, block_spec, item_describe_spec, item_reference_spec
from texture_gen.core.color.presets import get_preset
from texture_gen.domain.color import Color
from texture_gen.domain.spec import TextureSpec
from texture_gen.domain.types import Face, RGBAImage, Severity
from texture_gen.errors import GenerationError, SpecError
from texture_gen.pipeline import PipelineContext, build_pipeline, resolve_spec, start_context

MOSS = ("#2f3d24", "#46593a", "#5f7a4f", "#7d9a66", "#a3bd88")


def _loader(img: RGBAImage) -> tuple[list[Path], Callable[[Path], RGBAImage]]:
    calls: list[Path] = []

    def load(path: Path) -> RGBAImage:
        calls.append(path)
        return img.copy()

    return calls, load


def _run(spec: TextureSpec, img: RGBAImage | None = None) -> PipelineContext:
    resolved = resolve_spec(spec)
    _, load = _loader(img if img is not None else np.zeros((1, 1, 4), np.uint8))
    return build_pipeline(resolved, load_image=load).run(start_context(resolved))


def _names(spec: TextureSpec) -> tuple[str, ...]:
    return build_pipeline(resolve_spec(spec), load_image=lambda p: np.zeros(1)).stage_names


def test_stage_lists(tmp_path: Path) -> None:
    ref = tmp_path / "ref.png"
    tail = ("post_process", "validate", "render_preview")
    load = ("load_reference", "preprocess", "resolve_palette", "downscale")
    assert _names(item_reference_spec(ref)) == load + tail
    assert _names(block_reference_spec(ref)) == load + tail
    assert _names(block_spec()) == ("resolve_palette", "generate", *tail)
    assert _names(item_describe_spec()) == ("resolve_palette", "rasterize_shape", *tail)


def test_describe_item_waits_for_spec_006() -> None:
    with pytest.raises(GenerationError) as info:
        _run(item_describe_spec())
    assert info.value.stage == "rasterize_shape"
    assert isinstance(info.value.__cause__, SpecError)
    assert "SPEC-006" in str(info.value)


def test_reference_item_end_to_end_in_memory(tmp_path: Path) -> None:
    ctx = _run(item_reference_spec(tmp_path / "sword.png"), synthetic_sword(256))
    texture = ctx.faces[Face.ALL]
    assert list(ctx.faces) == [Face.ALL]
    assert texture.shape == (16, 16, 4)
    assert set(np.unique(texture[..., 3])) <= {0, 255}
    assert ctx.reference_mask is not None
    assert ctx.report is not None
    assert ctx.report.metrics.silhouette_iou is not None
    assert ctx.preview is not None
    assert ctx.preview.ndim == 3


def test_reference_block_is_seamless(tmp_path: Path) -> None:
    ctx = _run(block_reference_spec(tmp_path / "b.png"), smooth_noise_block(MOSS, size=64))
    assert ctx.report is not None
    assert ctx.report.metrics.tiling_score is not None
    assert ctx.report.metrics.tiling_score >= 0.9
    assert ctx.reference_mask is None


def test_loader_gets_the_resolved_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    resolved = resolve_spec(item_reference_spec(Path("ref.png")))
    calls, load = _loader(synthetic_sword(128))
    build_pipeline(resolved, load_image=load).run(start_context(resolved))
    assert calls == [tmp_path / "ref.png"]


def test_block_faces_are_independent_of_each_other() -> None:
    one = _run(block_spec(faces={"all": {"generator": "stone"}}))
    two = _run(block_spec(faces={"all": {"generator": "stone"}, "top": {"generator": "stone"}}))
    assert set(two.faces) == {Face.ALL, Face.TOP}
    assert np.array_equal(one.faces[Face.ALL], two.faces[Face.ALL])
    assert not np.array_equal(two.faces[Face.ALL], two.faces[Face.TOP])


def test_describe_block_output_uses_palette_colors_only() -> None:
    ctx = _run(block_spec())
    assert ctx.palette is not None
    allowed = {color.rgba for color in ctx.palette.colors}
    pixels = {tuple(int(c) for c in px) for px in ctx.faces[Face.ALL].reshape(-1, 4)}
    assert pixels <= allowed


def test_single_outline_color_joins_the_palette(tmp_path: Path) -> None:
    spec = item_reference_spec(
        tmp_path / "s.png", post={"outline": "single", "outline_color": "#2a1a10"}
    )
    ctx = _run(spec, synthetic_sword(128))
    assert ctx.palette is not None
    assert ctx.palette.ramps[-1] == (Color("#2a1a10"),)


def test_multi_face_issues_name_their_face() -> None:
    spec = block_spec(
        faces={"all": {"generator": "stone"}, "top": {"generator": "stone"}},
        palette={"preset": "vanilla_stone"},
        post={"max_colors": 2},
    )
    ctx = _run(spec)
    assert ctx.report is not None
    messages = [i.message for i in ctx.report.issues_with(Severity.ERROR)]
    assert any(m.startswith("face 'all': ") for m in messages)
    assert any(m.startswith("face 'top': ") for m in messages)


def test_single_face_issues_have_no_prefix() -> None:
    ctx = _run(
        block_spec(
            palette={"preset": "vanilla_stone"},
            post={"max_colors": 2},
            faces={"all": {"generator": "stone"}},
        )
    )
    assert ctx.report is not None
    assert ctx.report.issues
    assert not any(i.message.startswith("face ") for i in ctx.report.issues)


def test_report_keeps_the_resolved_spec() -> None:
    ctx = _run(block_spec())
    assert ctx.report is not None
    assert ctx.report.spec == ctx.spec
    assert ctx.spec.post.tiling == "seamless"


def test_preview_palette_is_resolved() -> None:
    ctx = _run(
        block_spec(palette={"preset": "vanilla_stone"}, faces={"all": {"generator": "stone"}})
    )
    assert ctx.palette == get_preset("vanilla_stone")
