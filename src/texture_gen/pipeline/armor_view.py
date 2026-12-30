"""What the preview and the report say about worn armor (SPEC-039)."""

from texture_gen.core.model import high_rows, resolve_model
from texture_gen.core.preview import Panel
from texture_gen.core.preview.worn import worn_rows
from texture_gen.domain.armor import ARMOR_MODELS
from texture_gen.domain.model import ModelSpec
from texture_gen.domain.report import Issue
from texture_gen.domain.types import Face, Severity
from texture_gen.pipeline.context import PipelineContext


def armor_rows(ctx: PipelineContext, model: ModelSpec | None) -> list[list[Panel]]:
    """The armor on a player, with its other layer when there is one."""
    armor = ctx.spec.armor
    assert armor is not None
    own = model or resolve_model(ARMOR_MODELS[armor.layer])
    other = None
    if ctx.other_layer is not None:
        name = ARMOR_MODELS["outer" if armor.layer == "leggings" else "leggings"]
        other = ctx.other_layer, resolve_model(name)
    pieces = [piece for piece in armor.pieces if not armor.show or piece in armor.show]
    return worn_rows((ctx.faces[Face.ALL], own), other, armor.body, pieces or armor.pieces)


def armor_issues(ctx: PipelineContext) -> list[Issue]:
    """Boots or a belt painted so high that they cover another piece."""
    armor = ctx.spec.armor
    if armor is None or ctx.spec.compose is None:
        return []
    model = resolve_model(ARMOR_MODELS[armor.layer])
    if ctx.faces[Face.ALL].shape[:2] != model.atlas:
        return []  # its own boxes, in another place
    return [
        Issue(
            severity=Severity.WARNING,
            code="ARMOR_ROWS",
            message=f"{name} painted {tall} pixels high; the game's own: {usual}",
            hint=(
                "They are painted on the whole leg or trunk and cover the other piece: paint only "
                "the lower rows, unless it is meant to be tall"
            ),
        )
        for name, tall, usual in high_rows(ctx.faces[Face.ALL], model)
    ]
