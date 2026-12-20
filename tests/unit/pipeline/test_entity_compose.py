"""SPEC-020 CA4, CA5, CA6 and CA9: a new mob texture painted on the creeper model."""

from typing import Any

import numpy as np
import pytest

from helpers.entity import LEGS, frost_creeper, single_part
from texture_gen.core.model import face_rects, get_model, sides_rect, uv_mask
from texture_gen.domain.model import CubeFace
from texture_gen.domain.spec import TextureSpec
from texture_gen.domain.types import Face, RGBAImage, Severity
from texture_gen.errors import GenerationError, SpecError
from texture_gen.infra.image_io import load_image
from texture_gen.pipeline import PipelineContext, build_pipeline, resolve_spec, start_context

CREEPER = get_model("creeper").model
HEAD = CREEPER.part("head").cubes[0]
BODY = CREEPER.part("body").cubes[0]


def _no_vanilla(texture: str, version: str | None) -> RGBAImage:
    raise SpecError(texture)


def _run(data: dict[str, Any]) -> tuple[tuple[str, ...], PipelineContext]:
    spec = resolve_spec(TextureSpec.model_validate(data))
    pipeline = build_pipeline(spec, load_image=load_image, load_vanilla=_no_vanilla)
    return pipeline.stage_names, pipeline.run(start_context(spec))


def _codes(ctx: PipelineContext) -> set[str]:
    assert ctx.report is not None
    return {issue.code for issue in ctx.report.issues}


def _painted(ctx: PipelineContext) -> np.ndarray:
    return ctx.faces[Face.ALL][..., 3] > 0


def _rect_mask(rect: tuple[int, int, int, int]) -> np.ndarray:
    mask = np.zeros((32, 64), dtype=bool)
    u, v, w, h = rect
    mask[v : v + h, u : u + w] = True
    return mask


def test_stages_and_atlas_size() -> None:
    stages, ctx = _run(frost_creeper())
    assert stages == (
        "resolve_palette", "compose", "post_process", "validate", "render_preview",
    )  # fmt: skip
    assert ctx.faces[Face.ALL].shape == (32, 64, 4)


def test_part_and_face_paint_only_that_rectangle() -> None:
    """CA4."""
    _, ctx = _run(single_part("head", face="front"))
    assert np.array_equal(_painted(ctx), _rect_mask(face_rects(HEAD)[CubeFace.FRONT]))


def test_sides_paint_the_continuous_strip() -> None:
    """CA4: 'sides' is one strip, so a bevel lights only its outer edges."""
    _, ctx = _run(single_part("body", face="sides"))
    assert np.array_equal(_painted(ctx), _rect_mask(sides_rect(BODY)))


def test_face_local_coordinates() -> None:
    shape = {"type": "pixels", "points": [[0, 0]]}
    _, ctx = _run(single_part("head", face="front", shape=shape))
    u, v, _, _ = face_rects(HEAD)[CubeFace.FRONT]
    assert np.argwhere(_painted(ctx)).tolist() == [[v, u]]


def test_bevel_is_worked_out_per_face() -> None:
    _, ctx = _run(single_part("head", face="all", shading="bevel"))
    img = ctx.faces[Face.ALL]
    u, v, _, h = face_rects(HEAD)[CubeFace.FRONT]
    light, dark = img[v, u + 2, :3].sum(), img[v + h - 1, u + 2, :3].sum()
    assert light > dark


def test_full_coverage_has_no_unpainted_face() -> None:
    """CA5."""
    _, ctx = _run(frost_creeper())
    assert ctx.report is not None
    assert ctx.report.metrics.uv_coverage == 1.0
    assert "UNPAINTED_FACE" not in _codes(ctx)
    assert not (_painted(ctx) & ~uv_mask(CREEPER)).any()


def test_missing_face_is_named() -> None:
    """CA5."""
    data = frost_creeper()
    data["compose"]["layers"].append(
        {
            "part": "body",
            "face": "back",
            "erase": True,
            "shape": {"type": "pixels", "points": [[1, 1]]},
        }
    )
    _, ctx = _run(data)
    assert ctx.report is not None
    issue = next(i for i in ctx.report.issues if i.code == "UNPAINTED_FACE")
    assert issue.severity is Severity.WARNING
    assert "body.back" in issue.message
    assert ctx.report.metrics.uv_coverage is not None
    assert ctx.report.metrics.uv_coverage < 1.0


def test_paint_outside_the_faces_is_reported() -> None:
    data = frost_creeper()
    data["compose"]["layers"].append(
        {"shape": {"type": "pixels", "points": [[63, 31]]}, "material": "dark"}
    )
    _, ctx = _run(data)
    assert ctx.report is not None
    issue = next(i for i in ctx.report.issues if i.code == "PAINT_OUTSIDE_UV")
    assert issue.severity is Severity.INFO


def test_emissive_layer_holds_only_glowing_pixels() -> None:
    """CA6."""
    _, ctx = _run(frost_creeper())
    assert ctx.emissive is not None
    glowing = ctx.emissive[..., 3] > 0
    u, v, _, _ = face_rects(HEAD)[CubeFace.FRONT]
    assert int(glowing.sum()) == 4
    assert glowing[v + 2, u + 1] and glowing[v + 2, u + 6]
    img = ctx.faces[Face.ALL]
    assert np.array_equal(ctx.emissive[glowing], img[glowing])


def test_no_emissive_without_glowing_materials() -> None:
    _, ctx = _run(single_part("head"))
    assert ctx.emissive is None


@pytest.mark.parametrize(
    ("layer", "match"),
    [
        ({"part": "tail"}, r"no part 'tail'.*head, body, right_hind_leg"),
        ({"part": "head", "cube": 3}, r"part 'head' has 1 cube\(s\)"),
    ],
)
def test_unknown_part_or_cube_lists_the_valid_ones(layer: dict[str, Any], match: str) -> None:
    data = single_part("head")
    data["compose"]["layers"] = [{"material": "red", **layer}]
    with pytest.raises(GenerationError, match=match) as info:
        _run(data)
    assert isinstance(info.value.__cause__, SpecError)


def test_unknown_model_lists_the_valid_ones() -> None:
    data = frost_creeper()
    data["compose"]["model"] = "dragon"
    with pytest.raises(GenerationError, match="creeper, iron_golem, zombie"):
        _run(data)


def test_same_spec_same_bytes() -> None:
    _, first = _run(frost_creeper())
    _, second = _run(frost_creeper())
    assert np.array_equal(first.faces[Face.ALL], second.faces[Face.ALL])
    assert first.preview is not None
    assert second.preview is not None
    assert np.array_equal(first.preview, second.preview)


def test_legs_share_their_texture() -> None:
    _, ctx = _run(frost_creeper())
    leg = CREEPER.part(LEGS[0]).cubes[0]
    assert _painted(ctx)[_rect_mask(sides_rect(leg))].all()


def test_golden_creeper_preview(golden: Any) -> None:
    """CA9."""
    _, ctx = _run(frost_creeper())
    assert ctx.preview is not None
    golden("entity/frost_creeper_preview", ctx.preview)
