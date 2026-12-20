"""SPEC-018 CA7/CA10: the compose pipeline for items and blocks."""

import numpy as np

from conftest import GoldenCheck
from helpers.compose import GEM_ITEM, STONE_BLOCK, compose_spec
from helpers.vanilla import fake_stone
from texture_gen.domain.types import Face, RGBAImage, Severity
from texture_gen.errors import SpecError
from texture_gen.pipeline import build_pipeline, resolve_spec, start_context


def _load_vanilla(texture: str, version: str | None) -> RGBAImage:
    if texture == "block/stone":
        return fake_stone()
    raise SpecError(texture)


def _no_image(path: object) -> RGBAImage:
    raise AssertionError(path)


def _run(data: dict[str, object]):  # type: ignore[no-untyped-def]
    spec = resolve_spec(compose_spec(data))
    pipeline = build_pipeline(spec, load_image=_no_image, load_vanilla=_load_vanilla)
    return spec, pipeline, pipeline.run(start_context(spec))


def test_item_stages_and_outline() -> None:
    spec, pipeline, ctx = _run(GEM_ITEM)
    assert spec.post.outline == "darken_base"
    assert spec.post.tiling == "none"
    assert pipeline.stage_names == ("resolve_palette", "compose", "post_process", "validate",
                                    "render_preview")  # fmt: skip
    img = ctx.faces[Face.ALL]
    assert img.shape == (16, 16, 4)
    assert ctx.report is not None
    assert not ctx.report.issues_with(Severity.ERROR)
    assert ctx.report.metrics.palette_compliance == 1.0
    assert ctx.report.metrics.components == 1


def test_block_is_seamless_and_uses_the_material_palette() -> None:
    spec, _, ctx = _run(STONE_BLOCK)
    assert spec.post.tiling == "seamless"
    assert ctx.palette is not None
    assert len(ctx.palette.ramps) == 2
    img = ctx.faces[Face.ALL]
    assert (img[..., 3] == 255).all()
    assert ctx.report is not None
    assert ctx.report.metrics.palette_compliance == 1.0
    assert not ctx.report.issues_with(Severity.ERROR)


def test_same_spec_same_bytes() -> None:
    first = _run(STONE_BLOCK)[2].faces[Face.ALL]
    assert np.array_equal(first, _run(STONE_BLOCK)[2].faces[Face.ALL])


def test_golden_compose_item(golden: GoldenCheck) -> None:
    ctx = _run(GEM_ITEM)[2]
    assert ctx.preview is not None
    golden("compose/ruby_gem_preview", ctx.preview)


def test_golden_compose_block(golden: GoldenCheck) -> None:
    ctx = _run(STONE_BLOCK)[2]
    assert ctx.preview is not None
    golden("compose/ruby_bricks_preview", ctx.preview)
