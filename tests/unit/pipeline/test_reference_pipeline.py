"""SPEC-019 CA3/CA5/CA6/CA7: a compose spec guided by a reference image."""

from pathlib import Path
from typing import Any

import numpy as np
import pytest

from helpers.reference import disc_on_blue, guided_item, save_reference
from texture_gen.domain.spec import TextureSpec
from texture_gen.domain.types import Face, RGBAImage, Severity
from texture_gen.errors import GenerationError, SpecError
from texture_gen.infra.image_io import load_image
from texture_gen.pipeline import PipelineContext, build_pipeline, resolve_spec, start_context


def _no_vanilla(texture: str, version: str | None) -> RGBAImage:
    raise SpecError(texture)


def _run(data: dict[str, Any]) -> tuple[TextureSpec, tuple[str, ...], PipelineContext]:
    spec = resolve_spec(TextureSpec.model_validate(data))
    pipeline = build_pipeline(spec, load_image=load_image, load_vanilla=_no_vanilla)
    return spec, pipeline.stage_names, pipeline.run(start_context(spec))


@pytest.fixture
def ref(tmp_path: Path) -> Path:
    return save_reference(tmp_path / "refs")


def test_stages_and_metrics(ref: Path) -> None:
    spec, stages, ctx = _run(guided_item(ref))
    assert stages == (
        "load_reference", "preprocess", "analyze_reference", "resolve_palette", "compose",
        "post_process",
        "validate", "render_preview",
    )  # fmt: skip
    assert spec.compose is not None
    assert spec.compose.reference is not None
    assert spec.compose.reference.path.is_absolute()
    assert ctx.report is not None
    metrics = ctx.report.metrics
    assert metrics.reference_distance is not None
    assert metrics.reference_distance < 0.1
    assert metrics.silhouette_iou is not None
    assert metrics.silhouette_iou >= 0.7
    assert not ctx.report.issues_with(Severity.ERROR)
    assert "OFF_REFERENCE_COLORS" not in {i.code for i in ctx.report.issues}


def test_region_follows_the_image(ref: Path) -> None:
    ctx = _run(guided_item(ref))[2]
    img = ctx.faces[Face.ALL]
    alpha = img[..., 3] > 0
    assert alpha[8, 8]
    assert not alpha[0, 0]
    center, edge = img[8, 8, :3], img[8, 3, :3]
    assert center[1] > edge[1]  # the yellow core stays lighter (more green) than the ruby


def test_preview_gets_a_reference_row(ref: Path) -> None:
    with_ref = _run(guided_item(ref))[2].preview
    plain = guided_item(ref)
    plain["compose"].pop("reference")
    plain["compose"]["materials"] = {"ruby": {"color": "#b3283a"}}
    plain["compose"]["layers"] = [
        {"shape": {"type": "ellipse", "cx": 8, "cy": 8, "rx": 5, "ry": 5}, "material": "ruby"}
    ]
    without = _run(plain)[2].preview
    assert with_ref is not None
    assert without is not None
    assert with_ref.shape[0] > without.shape[0]


def test_off_reference_colors_warn(ref: Path) -> None:
    data = guided_item(ref, color="#30c040")
    data["compose"]["materials"]["core"] = {"color": "#20a0f0", "shades": 2}
    report = _run(data)[2].report
    assert report is not None
    assert report.passed
    assert "OFF_REFERENCE_COLORS" in {i.code for i in report.issues}


def test_ref_index_out_of_range_names_the_group_count(ref: Path) -> None:
    data = guided_item(ref, color="ref:7")
    with pytest.raises(GenerationError, match=r"ref:7.*2 groups") as info:
        _run(data)
    assert isinstance(info.value.__cause__, SpecError)


def test_same_spec_same_bytes(ref: Path) -> None:
    first = _run(guided_item(ref))[2].faces[Face.ALL]
    assert np.array_equal(first, _run(guided_item(ref))[2].faces[Face.ALL])


def test_block_keeps_the_whole_image(tmp_path: Path) -> None:
    path = save_reference(tmp_path)
    data = guided_item(path) | {"kind": "block", "name": "disc_block"}
    ctx = _run(data)[2]
    img = ctx.faces[Face.ALL]
    assert img.shape == (16, 16, 4)
    assert ctx.source is not None
    assert ctx.source.shape[:2] == disc_on_blue().shape[:2]
