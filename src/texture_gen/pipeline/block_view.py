"""What the preview and the report say about blocks with a model, states or blades."""

from collections.abc import Mapping, Sequence

import numpy as np

from texture_gen.core.model import overhang, plant_model, resolve_model
from texture_gen.core.preview import Panel, iso_cube, upscale, zoom_to
from texture_gen.core.preview.ground import Standing, in_rows, on_the_ground, standing
from texture_gen.domain.model import ModelSpec
from texture_gen.domain.report import Issue
from texture_gen.domain.sketch import sketches
from texture_gen.domain.spec import TextureSpec
from texture_gen.domain.types import Face, RGBAImage, Severity
from texture_gen.pipeline.context import PipelineContext
from texture_gen.pipeline.resolve import fitted_model

BLOCK = 16.0
MAX_VIEWS = 18
"""Most states or stages shown."""
_CUBE = 128
_LISTED = 8

type Half = tuple[RGBAImage, RGBAImage | None]
"""The lower half of a plant and, if it is tall, the upper one."""


def _cube(faces: Mapping[Face, RGBAImage]) -> RGBAImage:
    def pick(*wanted: Face) -> RGBAImage:
        face = next((face for face in wanted if face in faces), next(iter(faces)))
        return zoom_to(faces[face], _CUBE, 4).image

    top, side = pick(Face.TOP, Face.ALL), pick(Face.SIDE, Face.ALL)
    front = pick(Face.FRONT, Face.SIDE, Face.ALL)
    return iso_cube(top, side, front, scale=max(1, _CUBE // (4 * top.shape[0])))


def _halves(ctx: PipelineContext) -> list[tuple[str, Half]]:
    """Every stage of a plant (or the plant), with its label."""
    block = ctx.spec.block
    assert block is not None
    upper = {key: faces[Face.ALL] for key, faces in ctx.extras.items() if key.endswith("upper")}
    if not block.stages:
        main = ctx.require_faces()[Face.ALL]
        return [("PLANT", (main, upper.get("upper")))]
    return [
        (f"STAGE {i}", (ctx.extras[f"stage{i}"][Face.ALL], upper.get(f"stage{i}_upper")))
        for i in range(len(block.stages))
    ]


def _blades(spec: TextureSpec, half: Half) -> tuple[list[Standing], list[float]]:
    assert spec.block is not None
    assert spec.block.shape is not None
    shape = spec.block.shape
    drawn = [img for img in half if img is not None]
    things = [(img, plant_model(shape, (img.shape[0], img.shape[1]))) for img in drawn]
    return things, [BLOCK * index for index in range(len(drawn))]


def _plant_rows(ctx: PipelineContext) -> list[list[Panel]]:
    halves = _halves(ctx)
    main = Panel("ON THE GROUND", on_the_ground(*_blades(ctx.spec, halves[-1][1]), plant=True))
    views = [Panel(label, standing(*_blades(ctx.spec, half), plant=True)) for label, half in halves]
    states: list[tuple[str, Half]] = [
        (sketch.key.upper(), (ctx.extras[sketch.key][Face.ALL], None))
        for sketch in sketches(ctx.spec)
        if ctx.spec.block is not None and ctx.spec.block.states
    ]
    views += [
        Panel(label, standing(*_blades(ctx.spec, half), plant=True)) for label, half in states
    ]
    more = views[:MAX_VIEWS] if len(views) > 1 else []
    upper = halves[-1][1][1]
    if upper is not None:
        zoom = zoom_to(np.concatenate([upper, halves[-1][1][0]]), 224)
        return [[main, Panel("BOTH HALVES", upscale(zoom.image, zoom.factor))], *in_rows(more)]
    return [[main], *in_rows(more)]


def block_rows(ctx: PipelineContext, model: ModelSpec | None) -> list[list[Panel]]:
    """The block on the ground (with a model or blades) and one view of each state."""
    if ctx.spec.is_plant:
        return _plant_rows(ctx)
    views, rows = [], []
    if model is not None:
        rows.append([Panel("ON THE GROUND", on_the_ground([(ctx.faces[Face.ALL], model)]))])
    for sketch in sketches(ctx.spec)[:MAX_VIEWS]:
        faces = ctx.extras[sketch.key]
        if sketch.compose.model is None:
            view = _cube(faces)
        else:
            own, _ = fitted_model(ctx.spec, resolve_model(sketch.compose.model, small=True))
            view = standing([(faces[Face.ALL], own)])
        views.append(Panel(sketch.key.upper(), view))
    return [*rows, *in_rows(views)]


def _floats(img: RGBAImage, where: str) -> list[Issue]:
    rows = np.flatnonzero(img[..., 3].any(axis=1))
    gap = 0 if len(rows) == 0 else img.shape[0] - 1 - int(rows[-1])
    if gap == 0:
        return []
    return [
        Issue(
            severity=Severity.WARNING,
            code="PLANT_FLOATS",
            message=f"{where}the plant ends {gap} pixel(s) above the ground",
            hint="Draw the stem down to the last row, unless it should float",
        )
    ]


def _seam(lower: RGBAImage, upper: RGBAImage, where: str) -> list[Issue]:
    """The columns where one half touches the other and the other has nothing near."""
    top, bottom = lower[0, :, 3] > 0, upper[-1, :, 3] > 0
    apart = _alone(top, bottom) + _alone(bottom, top)
    if not apart and top.any():
        return []
    listed = ", ".join(map(str, sorted(set(apart))[:_LISTED]))
    what = f"columns {listed} have no pair" if apart else "neither half reaches the other"
    return [
        Issue(
            severity=Severity.WARNING,
            code="PLANT_SEAM",
            message=f"{where}the two halves do not meet: {what}",
            hint="The first row of the lower half and the last row of the upper one touch",
        )
    ]


def _alone(one: np.ndarray, other: np.ndarray) -> list[int]:
    near = other.copy()
    near[1:] |= other[:-1]
    near[:-1] |= other[1:]
    return [int(column) for column in np.flatnonzero(one & ~near)]


def _overhang_issue(models: Sequence[ModelSpec]) -> list[Issue]:
    for model in models:
        around = overhang(model)
        if around is not None:
            aside = min(around[0]) < 0 or max(around[1][0], around[1][2]) > BLOCK
            low, high = ([f"{value:g}" for value in corner] for corner in around)
            return [
                Issue(
                    severity=Severity.WARNING if aside else Severity.INFO,
                    code="BLOCK_OVERHANG",
                    message=(
                        f"the model goes from [{', '.join(low)}] to [{', '.join(high)}], outside "
                        "its block (0 to 16)"
                    ),
                    hint=(
                        "What is outside disappears together with the block, at the edge of the "
                        "screen, and other blocks may cover it. Fine for a small piece"
                    ),
                )
            ]
    return []


def block_issues(ctx: PipelineContext) -> list[Issue]:
    """Problems only a block has: it leaves its place, floats, or its halves do not meet."""
    spec = ctx.spec
    block = spec.block
    if block is not None and block.shape is not None:
        issues = []
        for label, (lower, upper) in _halves(ctx):
            where = f"{label.lower()}: " if block.stages else ""
            issues += _floats(lower, where) if block.shape == "cross" else []
            issues += [] if upper is None else _seam(lower, upper, where)
        return issues
    if spec.kind != "block" or spec.compose is None:
        return []
    models = [spec.compose.model, *(sketch.compose.model for sketch in sketches(spec))]
    return _overhang_issue(
        [fitted_model(spec, resolve_model(m, small=True))[0] for m in models if m is not None]
    )
