"""The files of blocks that are not cubes: their models for the game (SPEC-037, SPEC-038)."""

import json
from pathlib import Path
from typing import Any

import numpy as np

from texture_gen.application.layout import BLOCK_MODEL_SUFFIX, TextureFiles
from texture_gen.core.model import (
    block_model,
    particle_texture,
    plant_model,
    resolve_model,
    seen_alpha,
)
from texture_gen.domain.sketch import sketches
from texture_gen.domain.spec import TextureSpec
from texture_gen.domain.types import Face, RGBAImage
from texture_gen.pipeline import PipelineContext, fitted_model

ANY_MOD = "modid"
"""Namespace of the files that are not in a mod yet."""
_OPAQUE = 255


def _id(name: str) -> str:
    return f"{ANY_MOD}:block/{name}"


def _render(spec: TextureSpec, alpha: Any) -> str:
    """How the game draws the block, by the pixels its faces show."""
    if spec.block is not None and spec.block.render != "auto":
        return spec.block.render
    if (alpha == _OPAQUE).all():
        return "solid"
    return "translucent" if ((alpha > 0) & (alpha < _OPAQUE)).any() else "cutout"


def block_models(
    files: TextureFiles, spec: TextureSpec, ctx: PipelineContext
) -> tuple[dict[Path, Any], RGBAImage | None]:
    """The models of a block in the game's format, by file, and what flies when it breaks.

    A model that is not solid says so in ``render_type``, which only some mod loaders read.
    """
    paths = files.block_models(spec)
    if not paths:
        return {}, None
    faces = ctx.require_faces()
    main = faces.get(Face.ALL, next(iter(faces.values())))
    if spec.block is not None and spec.block.shape is not None:
        texture = _id(spec.name)
        blades = plant_model(spec.block.shape, (main.shape[0], main.shape[1]))
        return {paths[""]: block_model(blades, texture, texture, blades=True)}, None
    drawn = {sketch.key: sketch for sketch in sketches(spec)}
    particle: RGBAImage | None = None
    out: dict[Path, Any] = {}
    alphas = []
    for key, path in paths.items():
        compose = drawn[key].compose if key else spec.compose
        assert compose is not None
        assert compose.model is not None
        model, _ = fitted_model(spec, resolve_model(compose.model, small=True))
        images = [ctx.extras[key][Face.ALL]] if key else [main]
        if not key:
            images += [ctx.extras[one.key][Face.ALL] for one in drawn.values() if one.over]
        alphas += [seen_alpha(image, model) for image in images]
        particle = particle_texture(images[0], model) if particle is None else particle
        name = path.name.removesuffix(BLOCK_MODEL_SUFFIX)
        out[path] = block_model(model, _id(name), _id(files.particle.stem))
    render = _render(spec, np.concatenate(alphas))
    if render != "solid":
        out = {path: {"render_type": f"minecraft:{render}", **data} for path, data in out.items()}
    return out, particle


def json_text(data: Any) -> str:
    """JSON as the tool writes it."""
    return json.dumps(data, indent=2) + "\n"
