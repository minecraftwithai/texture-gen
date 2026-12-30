"""Pieces of a screen: their sheet, their preview and what the report says (SPEC-041)."""

from collections.abc import Iterator
from dataclasses import dataclass, replace

from texture_gen.core.gui import cut, filled, join, same_light, seams, stretched
from texture_gen.core.preview import MAX_SHEET_SIDE, Panel, upscale
from texture_gen.core.preview.font import text_size
from texture_gen.core.preview.sheet import GAP, LABEL_HEIGHT, LABEL_SCALE, PAD
from texture_gen.core.preview.upscale import zoom_to
from texture_gen.domain.gui import FULL, NORMAL, OLD_SHEET, GuiPiece, look_name, place
from texture_gen.domain.report import Issue
from texture_gen.domain.types import Face, RGBAImage, Severity
from texture_gen.errors import GenerationError
from texture_gen.pipeline.context import PipelineContext

FILLED = (0, 25, 50, 75, 100)
"""Percentages of a bar that the preview shows."""
_FACTORS = (6, 5, 4, 3, 2, 1)
"""Zooms of the pieces, the same for all: the largest that shows every one."""
_ROOM = 900
"""Height left for the pieces under the sheet."""
_COMPARISON = 200
"""Height of the row with a texture of the game."""
_WIDEST = MAX_SHEET_SIDE - 2 * PAD
_LISTED = 6


@dataclass(frozen=True)
class JoinPieces:
    """Put the pieces on their sheet, which becomes the texture."""

    name: str = "join_pieces"

    def __call__(self, ctx: PipelineContext) -> PipelineContext:
        """Join the drawings; from here on there is only the sheet."""
        gui = ctx.spec.gui
        if gui is None:
            msg = "join_pieces needs spec.gui"
            raise GenerationError(msg)
        drawings = {
            piece.name: {look: ctx.extras[f"{piece.name}.{look}"][Face.ALL] for look in piece.looks}
            for piece in gui.pieces
        }
        return replace(ctx, faces={Face.ALL: join(place(gui), drawings)}, extras={})


def _pieces(ctx: PipelineContext) -> Iterator[tuple[GuiPiece, dict[str, RGBAImage]]]:
    """Each piece with its looks, cut from the sheet: what is seen is what the game gets."""
    gui = ctx.spec.gui
    if gui is not None:
        sheet, img = place(gui), ctx.require_faces()[Face.ALL]
        for piece in gui.pieces:
            yield piece, cut(img, sheet, piece)


def _sizes(piece: GuiPiece) -> list[tuple[int, int]]:
    """The sizes to show; without any, one that lets the stretch be seen."""
    if piece.stretch is None:
        return []
    return list(piece.show_at) or [(piece.size[0] * 2, piece.size[1] * 2)]


def _panels(piece: GuiPiece, looks: dict[str, RGBAImage], factor: int) -> list[Panel]:
    def panel(label: str, img: RGBAImage) -> Panel:
        zoom = zoom_to(img, min(max(img.shape[:2]) * factor, _WIDEST))
        return Panel(label.upper(), upscale(zoom.image, zoom.factor))

    out = []
    if piece.fill is None:
        out = [panel(look_name(piece.name, look), img) for look, img in looks.items()]
    else:
        out = [
            panel(f"{piece.name} {at}", filled(looks[NORMAL], looks[FULL], piece.fill, at / 100))
            for at in FILLED
        ]
        others = {look: img for look, img in looks.items() if look not in (NORMAL, FULL)}
        out += [panel(look_name(piece.name, look), img) for look, img in others.items()]
    if piece.stretch is not None:
        out += [
            panel(f"{piece.name} {w}×{h}", stretched(looks[NORMAL], piece.stretch, (w, h)))
            for w, h in _sizes(piece)
        ]
    return out


def _wrapped(panels: list[Panel]) -> list[list[Panel]]:
    """The panels in rows no wider than a sheet."""
    rows: list[list[Panel]] = [[]]
    used = 0
    for panel in panels:
        width = max(panel.image.shape[1], text_size(panel.label, LABEL_SCALE)[1]) + GAP
        if rows[-1] and used + width - GAP > _WIDEST:
            rows.append([])
            used = 0
        rows[-1].append(panel)
        used += width
    return rows


def gui_rows(ctx: PipelineContext) -> list[list[Panel]]:
    """Every look of every piece, the sizes asked for, and the bars filling up."""
    rows: list[list[Panel]] = []
    room = _ROOM if ctx.comparison is None else _ROOM - _COMPARISON
    for factor in _FACTORS:
        rows = _wrapped([p for piece, looks in _pieces(ctx) for p in _panels(piece, looks, factor)])
        heights = [LABEL_HEIGHT + GAP + max(p.image.shape[0] for p in row) for row in rows if row]
        if sum(heights) <= room:
            return [row for row in rows if row]
    shown = []
    for row, height in zip(rows, heights, strict=True):
        room -= height
        if room >= 0:
            shown.append(row)
    return shown


def _warning(code: str, message: str, hint: str) -> Issue:
    return Issue(severity=Severity.WARNING, code=code, message=message, hint=hint)


def _numbers(name: str, values: list[int]) -> str:
    listed = ", ".join(str(value) for value in values[:_LISTED])
    return f"{name} {listed}" + (" …" if len(values) > _LISTED else "")


def _seam_issue(piece: GuiPiece, look: str, img: RGBAImage) -> Issue | None:
    if piece.stretch is None:
        return None
    rows, columns = seams(img, piece.stretch)
    found = [_numbers("row", rows)] if rows else []
    found += [_numbers("column", columns)] if columns else []
    if not found:
        return None
    return _warning(
        "GUI_SEAM",
        f"{look_name(piece.name, look)} shows a line where it repeats: {' and '.join(found)}",
        "The end of the part that repeats has to go on at its beginning: make it plain there, or "
        "move the detail into the corners with a larger 'border'",
    )


def gui_issues(ctx: PipelineContext) -> list[Issue]:
    """Seams, states that look the same and a sheet the game's code does not expect."""
    issues = []
    for piece, looks in _pieces(ctx):
        issues += [found for look, img in looks.items() if (found := _seam_issue(piece, look, img))]
        for look, img in looks.items():
            if look == NORMAL or not same_light(looks[NORMAL], img):
                continue
            if (looks[NORMAL] == img).all():
                message = f"{piece.name}: the state {look!r} is the same drawing as the normal one"
            else:
                message = f"{piece.name}: the state {look!r} changes only the hue"
            hint = "Change its shape or how light it is: not everyone tells colors apart"
            issues.append(_warning("GUI_STATE", message, hint))
    if ctx.spec.gui is not None and max(place(ctx.spec.gui).size) > OLD_SHEET:
        width, height = place(ctx.spec.gui).size
        issues.append(
            _warning(
                "GUI_SHEET",
                f"the sheet is {width}x{height}: the code of Minecraft 1.20.1 expects "
                f"{OLD_SHEET}x{OLD_SHEET} unless it is told another size",
                "Use two sheets, or give the size in the code when drawing",
            )
        )
    return issues
