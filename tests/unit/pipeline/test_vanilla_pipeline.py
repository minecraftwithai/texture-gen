"""``mode='vanilla'`` through the pipeline (SPEC-016)."""

import numpy as np
import pytest

from helpers.vanilla import fake_ore, fake_stone
from texture_gen.core.preview import block_sheet
from texture_gen.domain.spec import TextureSpec
from texture_gen.domain.types import Face, RGBAImage
from texture_gen.errors import GenerationError, SpecError
from texture_gen.pipeline import build_pipeline, build_review_pipeline, resolve_spec, start_context

TEXTURES = {"block/diamond_ore": fake_ore, "block/stone": fake_stone}


def _spec(**vanilla: object) -> TextureSpec:
    return TextureSpec.model_validate(
        {
            "name": "ruby_ore",
            "kind": "block",
            "mode": "vanilla",
            "vanilla": {
                "texture": "block/diamond_ore",
                "base": "block/stone",
                "version": "1.0",
                "recolor": [{"to": "#d01c3a"}],
                **vanilla,
            },
        }
    )


def _load(texture: str, version: str | None) -> RGBAImage:
    assert version == "1.0"
    return TEXTURES[texture]()


def _never(path: object) -> RGBAImage:
    raise AssertionError


def test_stage_list() -> None:
    names = build_pipeline(resolve_spec(_spec()), load_image=_never, load_vanilla=_load).stage_names
    assert names == ("load_vanilla", "recolor", "validate", "render_preview")
    review = build_review_pipeline(resolve_spec(_spec()), load_image=_never, load_vanilla=_load)
    assert review.stage_names == ("load_vanilla", "validate", "render_preview")


def test_resolved_vanilla_spec_has_no_outline() -> None:
    item = _spec().model_copy(update={"kind": "item"})
    assert resolve_spec(item).post.outline == "none"


def test_end_to_end() -> None:
    spec = resolve_spec(_spec())
    ctx = build_pipeline(spec, load_image=_never, load_vanilla=_load).run(start_context(spec))
    texture = ctx.faces[Face.ALL]
    assert texture.shape == (16, 16, 4)
    assert not np.array_equal(texture, fake_ore())
    assert ctx.report is not None
    assert ctx.preview is not None
    assert ctx.palette is None


def test_preview_has_the_before_after_row() -> None:
    spec = resolve_spec(_spec())
    ctx = build_pipeline(spec, load_image=_never, load_vanilla=_load).run(start_context(spec))
    assert ctx.preview is not None
    assert ctx.preview.shape[0] > block_sheet(ctx.faces).shape[0]


def test_wrong_size_names_the_right_one() -> None:
    spec = resolve_spec(_spec()).model_copy(update={"size": 32})
    with pytest.raises(GenerationError) as info:
        build_pipeline(spec, load_image=_never, load_vanilla=_load).run(start_context(spec))
    assert info.value.stage == "load_vanilla"
    assert isinstance(info.value.__cause__, SpecError)
    assert "size=16" in str(info.value)


def test_without_a_vanilla_loader() -> None:
    spec = resolve_spec(_spec())
    with pytest.raises(GenerationError, match="vanilla"):
        build_pipeline(spec, load_image=_never).run(start_context(spec))
