"""SPEC-022: grid textures through the whole pipeline (items, blocks and mobs)."""

from typing import Any

import numpy as np
import pytest

from conftest import GoldenCheck
from helpers.compose import GEM_ITEM, STONE_BLOCK
from helpers.custom_model import crab
from helpers.entity import frost_creeper, single_part
from helpers.grid import (
    BRICK_LEGEND,
    BRICK_ROWS,
    GEM_LEGEND,
    GEM_ROWS,
    GRASS_BOTTOM,
    GRASS_LEGEND,
    GRASS_SIDE,
    GRASS_TOP,
    drawn,
    grass_block,
    grid_bricks,
    grid_gem,
)
from texture_gen.core.model import face_rects, get_model, resolve_model
from texture_gen.domain.model import CubeFace
from texture_gen.domain.spec import TextureSpec
from texture_gen.domain.types import Face, Severity
from texture_gen.errors import GenerationError
from texture_gen.infra.image_io import load_image
from texture_gen.pipeline import PipelineContext, build_pipeline, resolve_spec, start_context

FACE_ROWS = [
    "........",
    "........",
    ".kk..kk.",
    ".kw..wk.",
    "...kk...",
    "..kkkk..",
    "..kkkk..",
    "..k..k..",
]


def run(data: dict[str, Any]) -> PipelineContext:
    spec = resolve_spec(TextureSpec.model_validate(data))
    return build_pipeline(spec, load_image=load_image).run(start_context(spec))


def _on_part(data: dict[str, Any], part: str, face: str, rows: list[str]) -> dict[str, Any]:
    data["compose"]["legend"] = GEM_LEGEND
    data["compose"]["layers"] = [
        {"part": part, "face": face, "shape": {"type": "grid", "rows": rows}}
    ]
    return data


def test_grid_on_a_face_of_a_vanilla_model() -> None:
    """CA7."""
    ctx = run(_on_part(single_part("head"), "head", "front", FACE_ROWS))
    painted = ctx.faces[Face.ALL][..., 3] > 0
    u, v, w, h = face_rects(get_model("creeper").model.part("head").cubes[0])[CubeFace.FRONT]
    expected = np.array([[char != "." for char in row] for row in FACE_ROWS])
    assert np.array_equal(painted[v : v + h, u : u + w], expected)
    assert painted.sum() == expected.sum()


def test_grid_on_a_face_of_a_new_model() -> None:
    """CA7."""
    ctx = run(_on_part(crab(), "right_claw", "front", ["kkkk", "klwk", "kkkk"]))
    img = ctx.faces[Face.ALL]
    assert ctx.spec.compose is not None
    assert ctx.spec.compose.model is not None
    cube = resolve_model(ctx.spec.compose.model).part("right_claw").cubes[0]
    u, v, _, _ = face_rects(cube)[CubeFace.FRONT]
    assert tuple(img[v + 1, u + 2]) == (0xFF, 0xC4, 0xC4, 255)
    assert (img[..., 3] > 0).sum() == 12


def test_grid_larger_than_the_face_is_an_error() -> None:
    """CA2."""
    with pytest.raises(GenerationError, match=r"9x1.*face 'front' of part 'head' \(8x8\)"):
        run(_on_part(single_part("head"), "head", "front", ["k" * 9]))


def test_on_all_faces_the_grid_is_clipped_to_each() -> None:
    ctx = run(_on_part(single_part("body"), "body", "all", ["k" * 8] * 12))
    painted = ctx.faces[Face.ALL][..., 3] > 0
    assert painted.sum() == 2 * (8 * 12 + 4 * 12 + 8 * 4)


def test_an_exact_emissive_color_glows_as_written() -> None:
    """CA4."""
    data = _on_part(single_part("head"), "head", "front", ["........", ".g....g."])
    data["compose"]["materials"] = {"glow": {"color": "#f4fff8", "shades": 1, "emissive": True}}
    data["compose"]["legend"] = {"g": "glow"}
    ctx = run(data)
    assert ctx.emissive is not None
    lit = ctx.emissive[ctx.emissive[..., 3] > 0]
    assert lit.tolist() == [[0xF4, 0xFF, 0xF8, 255]] * 2


# --- automatic retouching (CA1 and CA5) --------------------------------------------------------
@pytest.mark.parametrize("size", [16, 32, 64])
def test_an_item_comes_out_as_drawn_with_the_default_post(size: int) -> None:
    ctx = run(grid_gem(size=size))
    assert np.array_equal(ctx.faces[Face.ALL], drawn(GEM_ROWS, GEM_LEGEND, size, 4, 4))


def test_a_block_comes_out_as_drawn_with_the_default_post() -> None:
    ctx = run(grid_bricks())
    assert np.array_equal(ctx.faces[Face.ALL], drawn(BRICK_ROWS, BRICK_LEGEND, 16))
    post = ctx.spec.post
    assert (post.tiling, post.outline, post.remove_orphans) == ("none", "none", False)


def test_without_a_grid_the_automatic_retouching_stays() -> None:
    item = resolve_spec(TextureSpec.model_validate(GEM_ITEM)).post
    assert (item.tiling, item.outline, item.remove_orphans) == ("none", "darken_base", True)
    block = resolve_spec(TextureSpec.model_validate(STONE_BLOCK)).post
    assert (block.tiling, block.outline, block.remove_orphans) == ("seamless", "none", True)


def test_explicit_retouching_wins_over_the_grid() -> None:
    post = {"tiling": "seamless", "outline": "darken_base", "remove_orphans": True}
    resolved = resolve_spec(TextureSpec.model_validate(grid_bricks(post=post))).post
    assert (resolved.tiling, resolved.outline, resolved.remove_orphans) == (
        "seamless", "darken_base", True,
    )  # fmt: skip
    off = {"remove_orphans": False}
    assert not resolve_spec(
        TextureSpec.model_validate(GEM_ITEM | {"post": off})
    ).post.remove_orphans


def test_resolving_twice_changes_nothing() -> None:
    once = resolve_spec(TextureSpec.model_validate(grid_bricks()))
    assert resolve_spec(once) == once


def test_seams_of_a_drawn_block_are_a_warning() -> None:
    """The validation still tells, but a framed block may want its border: it is not an error."""
    rows = ["w" * 16 if y < 8 else "k" * 16 for y in range(16)]
    data = grid_bricks()
    data["compose"]["layers"][0]["shape"]["rows"] = rows
    report = run(data).report
    assert report is not None
    issue = next(issue for issue in report.issues if issue.code == "NOT_SEAMLESS")
    assert issue.severity is Severity.WARNING
    assert "border" in (issue.hint or "")


# --- faces (CA6) -------------------------------------------------------------------------------
def test_every_face_is_painted_with_its_own_layers() -> None:
    ctx = run(grass_block())
    assert list(ctx.faces) == [Face.TOP, Face.BOTTOM, Face.SIDE]
    for face, rows in ((Face.TOP, GRASS_TOP), (Face.SIDE, GRASS_SIDE), (Face.BOTTOM, GRASS_BOTTOM)):
        assert np.array_equal(ctx.faces[face], drawn(rows, GRASS_LEGEND, 16))


def test_a_painting_error_names_the_face() -> None:
    data = grass_block()
    side = [{"shape": {"type": "grid", "rows": ["g" * 17]}}]
    data["compose"]["faces"] = data["compose"]["faces"] | {"side": side}
    with pytest.raises(GenerationError, match=r"face 'side': layers\[0\].*17x1"):
        run(data)


def test_golden_block_with_faces(golden: GoldenCheck) -> None:
    preview = run(grass_block()).preview
    assert preview is not None
    golden("compose/purple_grass_preview", preview)


def test_golden_drawn_item(golden: GoldenCheck) -> None:
    preview = run(grid_gem()).preview
    assert preview is not None
    golden("compose/ruby_grid_preview", preview)


def test_golden_mob_with_a_drawn_face(golden: GoldenCheck) -> None:
    data = frost_creeper()
    data["compose"]["legend"] = GEM_LEGEND
    face = {"part": "head", "face": "front", "shape": {"type": "grid", "rows": FACE_ROWS}}
    data["compose"]["layers"] = [*data["compose"]["layers"][:7], face]
    preview = run(data).preview
    assert preview is not None
    golden("entity/drawn_creeper_preview", preview)
