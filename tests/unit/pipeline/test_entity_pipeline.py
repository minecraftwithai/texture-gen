"""``kind='entity'`` through the pipeline (SPEC-017): size kept, nothing of items/blocks applied."""

from dataclasses import replace

import numpy as np

from helpers.vanilla import MOB_SIZE, fake_mob
from texture_gen.core.preview import entity_panels
from texture_gen.core.preview.sheet import comparison_row, compose_sheet
from texture_gen.domain.spec import TextureSpec
from texture_gen.domain.types import Face, RGBAImage
from texture_gen.pipeline import build_pipeline, build_review_pipeline, resolve_spec, start_context


def _spec(**vanilla: object) -> TextureSpec:
    return TextureSpec.model_validate(
        {
            "name": "ruby_mob",
            "kind": "entity",
            "mode": "vanilla",
            "vanilla": {
                "texture": "entity/test_mob/test_mob",
                "version": "1.0",
                "recolor": [{"source": "#57a83a", "to": "#b0283a"}],
                **vanilla,
            },
        }
    )


def _load(texture: str, version: str | None) -> RGBAImage:
    assert texture == "entity/test_mob/test_mob"
    return fake_mob()


def _never(path: object) -> RGBAImage:
    raise AssertionError


def test_resolved_entity_spec() -> None:
    resolved = resolve_spec(_spec())
    assert resolved.post.tiling == "none"
    assert resolved.post.outline == "none"
    assert resolve_spec(resolved) == resolved


def test_entity_keeps_the_vanilla_size() -> None:
    spec = resolve_spec(_spec())
    pipeline = build_pipeline(spec, load_image=_never, load_vanilla=_load)
    assert pipeline.stage_names == ("load_vanilla", "recolor", "validate", "render_preview")
    ctx = pipeline.run(start_context(spec))
    out = ctx.faces[Face.ALL]
    assert out.shape[:2] == MOB_SIZE
    assert np.array_equal(out[..., 3], fake_mob()[..., 3])


def test_entity_report_and_preview() -> None:
    spec = resolve_spec(_spec())
    ctx = build_pipeline(spec, load_image=_never, load_vanilla=_load).run(start_context(spec))
    assert ctx.report is not None
    assert ctx.report.metrics.width == MOB_SIZE[1]
    assert ctx.report.metrics.height == MOB_SIZE[0]
    assert ctx.preview is not None
    new = ctx.faces[Face.ALL]
    expected = compose_sheet([*entity_panels(new), comparison_row(fake_mob(), new)])
    assert np.array_equal(ctx.preview, expected)


def test_review_pipeline_reloads_the_vanilla_for_the_comparison() -> None:
    spec = resolve_spec(_spec())
    edited = fake_mob()
    edited[31, 63] = (255, 0, 255, 255)
    start = replace(start_context(spec), faces={Face.ALL: edited})
    review = build_review_pipeline(spec, load_image=_never, load_vanilla=_load)
    ctx = review.run(start)
    assert ctx.report is not None
    assert ctx.preview is not None
