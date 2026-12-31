"""Put screens together from the textures of the work dir and of the game (SPEC-042)."""

import difflib
import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from texture_gen.application.layout import SPEC_SUFFIX, TextureFiles
from texture_gen.core.gui import cut
from texture_gen.core.screen import (
    Art,
    GameFont,
    Placed,
    lay_out,
    screen_issues,
    screen_sheet,
)
from texture_gen.domain.gui import GuiPiece, place
from texture_gen.domain.screen import FORMAT, Element, Override, ScreenResult, ScreenSpec
from texture_gen.domain.spec import TextureSpec
from texture_gen.domain.types import Face, RGBAImage
from texture_gen.errors import SpecError
from texture_gen.infra.image_io import load_image, save_png
from texture_gen.infra.vanilla import VanillaLibrary

SCREENS = "_screens"
"""Where the specs of the screens are, in the work dir."""
SCREEN_SUFFIX = ".screen.json"
SCREEN_PREVIEW = "_screen.png"
_SHOWN = ("piece", "state", "texture", "text", "wrap", "value", "grid")
"""Fields copied as they are to the file of the screen."""


@dataclass(frozen=True)
class Screens:
    """The screens of a work dir.

    Attributes:
        workdir: Where the textures and screens are.
        vanilla: The user's game.
        version: Minecraft version of the font and the icons; ``None``: the newest.
    """

    workdir: Path
    vanilla: VanillaLibrary
    version: str | None = None

    def preview(
        self, screen: ScreenSpec, overrides: Mapping[str, Override] | None = None
    ) -> ScreenResult:
        """Draw a screen and write where everything is.

        Args:
            screen: The screen.
            overrides: Other states, texts or values, by element, only for this preview.

        Raises:
            SpecError: Unknown pieces, icons, states or ids; the message says which exist.
            VanillaError: The game, which has the font and its icons, is not available.
        """
        folder = self.workdir / screen.name
        if (folder / f"{screen.name}{SPEC_SUFFIX}").is_file():
            msg = f"{screen.name!r} is already a texture: give the screen another name"
            raise SpecError(msg)
        shown = _changed(screen, overrides or {})
        art = self._art(shown)
        placed = lay_out(shown, art.measure)
        sheet, faint = screen_sheet(shown, placed, art)
        issues = (*faint, *screen_issues(placed, shown, art))
        path = folder / f"{screen.name}{SCREEN_SUFFIX}"
        preview = folder / f"{screen.name}{SCREEN_PREVIEW}"
        save_png(sheet, preview)
        if shown is not screen:  # the file has the screen as it was written
            placed = lay_out(screen, self._art(screen).measure)
        path.write_text(json.dumps(screen_data(screen, placed), indent=2) + "\n", encoding="utf-8")
        saved = self.workdir / SCREENS / f"{screen.name}.json"
        saved.parent.mkdir(parents=True, exist_ok=True)
        saved.write_text(screen.model_dump_json(indent=2) + "\n", encoding="utf-8")
        return ScreenResult(name=screen.name, preview_path=preview, screen_path=path, issues=issues)

    def saved(self, name: str) -> ScreenSpec:
        """A screen made before.

        Raises:
            SpecError: There is none with that name.
        """
        path = self.workdir / SCREENS / f"{name}.json"
        if not path.is_file():
            known = ", ".join(sorted(p.stem for p in path.parent.glob("*.json"))) or "none yet"
            msg = f"no screen named {name!r} ({known}): send its whole spec first"
            raise SpecError(msg)
        try:
            return ScreenSpec.model_validate_json(path.read_text(encoding="utf-8"))
        except ValidationError as exc:
            msg = f"the screen {name!r} was made by another version: send its whole spec again"
            raise SpecError(msg) from exc

    def data(self, name: str) -> Any | None:
        """What goes to the mod, if there is a screen with that name."""
        path = self.workdir / name / f"{name}{SCREEN_SUFFIX}"
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None

    # ------------------------------------------------------------------ art

    def _art(self, screen: ScreenSpec) -> Art:
        pieces: dict[str, tuple[GuiPiece, dict[str, RGBAImage]]] = {}
        icons: dict[str, RGBAImage] = {}
        for element in screen.everything():
            if element.piece is not None:
                if element.piece not in pieces:
                    pieces[element.piece] = self._named(element, self._piece, element.piece)
                _check_look(element, pieces[element.piece][0])
            if element.texture is not None and element.texture not in icons:
                icons[element.texture] = self._named(element, self._icon, element.texture)
        texts = any(element.type == "text" for element in screen.everything())
        font = GameFont(self.vanilla.read_font(self.version)) if texts else None
        return Art(pieces, icons, font)

    @staticmethod
    def _named[T](element: Element, load: Callable[[str], T], name: str) -> T:
        try:
            return load(name)
        except SpecError as exc:
            msg = f"element {element.id!r}: {exc}"
            raise SpecError(msg) from exc

    def _made(self, name: str) -> tuple[TextureSpec, RGBAImage]:
        files = TextureFiles(self.workdir / name, name)
        if not files.spec.is_file():
            made = sorted(path.parent.name for path in self.workdir.glob(f"*/*{SPEC_SUFFIX}"))
            msg = f"no generated texture named {name!r}: {_similar(name, made)}"
            raise SpecError(msg)
        spec = TextureSpec.model_validate_json(files.spec.read_text(encoding="utf-8"))
        path = files.faces(spec).get(Face.ALL)
        if path is None or not path.is_file():
            msg = f"{name!r} is a block with several faces, or its image is gone: use an item"
            raise SpecError(msg)
        return spec, load_image(path)

    def _piece(self, name: str) -> tuple[GuiPiece, dict[str, RGBAImage]]:
        sheet_name, piece_name = name.split("/")
        spec, img = self._made(sheet_name)
        if spec.gui is None:
            msg = f"{sheet_name!r} has no pieces: it is kind='{spec.kind}', not 'gui'"
            raise SpecError(msg)
        for piece in spec.gui.pieces:
            if piece.name == piece_name:
                return piece, cut(img, place(spec.gui), piece)
        known = ", ".join(piece.name for piece in spec.gui.pieces)
        msg = f"{sheet_name!r} has no piece {piece_name!r}: {known}"
        raise SpecError(msg)

    def _icon(self, name: str) -> RGBAImage:
        if "/" in name:
            return self.vanilla.read_texture(name, self.version)
        return self._made(name)[1]


def _similar(name: str, known: list[str]) -> str:
    close = difflib.get_close_matches(name, known, n=5)
    if close:
        return f"similar: {', '.join(close)}"
    return ", ".join(known) or "none yet"


def _check_look(element: Element, piece: GuiPiece) -> None:
    if element.state not in piece.looks:
        msg = (
            f"element {element.id!r}: {element.piece!r} has no state {element.state!r}: "
            f"{', '.join(piece.looks)}"
        )
        raise SpecError(msg)
    if element.type == "bar" and piece.fill is None:
        msg = f"element {element.id!r}: {element.piece!r} is not a bar: it needs 'fill'"
        raise SpecError(msg)


def _changed(screen: ScreenSpec, overrides: Mapping[str, Override]) -> ScreenSpec:
    """The screen with other states, texts and values."""
    if not overrides:
        return screen
    ids = [element.id for element in screen.everything()]
    for name in overrides:
        if name not in ids:
            msg = f"overrides: no element {name!r} in {screen.name!r}: {_similar(name, ids)}"
            raise SpecError(msg)

    def change(element: Element) -> Element:
        own = overrides.get(element.id)
        update: dict[str, Any] = {} if own is None else own.model_dump(exclude_none=True)
        update["children"] = tuple(change(child) for child in element.children)
        return element.model_copy(update=update)

    return screen.model_copy(update={"elements": tuple(change(e) for e in screen.elements)})


def screen_data(screen: ScreenSpec, placed: list[Placed]) -> dict[str, Any]:
    """Every element with its place, in drawing order (``gui_screens/<name>.json``)."""
    data: dict[str, Any] = {"format": FORMAT, "window": list(screen.window)}
    if screen.canvas is not None:
        data["canvas"] = list(screen.canvas)
    data["elements"] = [_element_data(one) for one in placed]
    return data


def _element_data(placed: Placed) -> dict[str, Any]:
    element, rect = placed.element, placed.rect
    fields = element.model_dump(mode="json")
    out: dict[str, Any] = {"id": element.id, "type": element.type}
    if placed.parents:
        out["parent"] = placed.parents[-1]
    if placed.fixed:
        out["fixed"] = True
    if element.link is None:
        out |= {"anchor": element.anchor, "at": list(element.at)}
    out |= {"x": rect.x, "y": rect.y, "width": rect.width, "height": rect.height}
    if element.piece is None:
        fields["state"] = None
    out |= {name: fields[name] for name in _SHOWN if fields[name] is not None}
    if element.type in ("text", "line") and element.color is not None:
        out["color"] = fields["color"]
    if element.type == "text":
        out["shadow"] = element.shadow
    if element.link is not None:
        points = [list(point) for point in placed.path]
        out |= {"link": list(element.link), "points": points, "thickness": element.thickness}
    return out
