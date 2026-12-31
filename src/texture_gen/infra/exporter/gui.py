"""Pieces of a screen in a mod: one sheet, or an image per piece from 1.20.2 on (SPEC-041)."""

import io
from collections.abc import Iterator
from typing import Any

from PIL import Image

from texture_gen.domain.export import MCMETA_SUFFIX
from texture_gen.domain.gui import GuiPiece, look_name, place, sheet_data
from texture_gen.infra.exporter.files import PlannedFile, json_bytes
from texture_gen.infra.exporter.kinds import KindExporter

SHEETS = "gui_sheets"
"""Folder of the places of the pieces, in the mod's assets."""


def _scaling(piece: GuiPiece) -> dict[str, Any] | None:
    """How the game stretches a piece on its own (``.mcmeta``)."""
    stretch = piece.stretch
    if stretch is None or stretch.type == "stretch":
        return None  # what the game does without a file
    data: dict[str, Any] = {
        "type": stretch.type,
        "width": piece.size[0],
        "height": piece.size[1],
    }
    if stretch.type == "nine_slice":
        data["border"] = dict(zip(("left", "top", "right", "bottom"), stretch.borders, strict=True))
    return {"gui": {"scaling": data}}


class GuiExporter(KindExporter):
    """The sheet with its places, or one image per piece."""

    folder = "gui"

    @property
    def lang_key(self) -> str | None:
        """None: a piece has no name in the game."""
        return None

    @property
    def _separate(self) -> bool:
        return self.rules.gui_sprites and self.spec.gui is not None

    def textures(self) -> list[PlannedFile]:
        """The sheet as it is, or cut into pieces."""
        if not self._separate:
            return super().textures()
        return list(self._sprites())

    def _sprites(self) -> Iterator[PlannedFile]:
        gui = self.spec.gui
        assert gui is not None
        folder = self.assets / "textures" / self.folder / "sprites" / self.spec.name
        places = place(gui).places
        with Image.open(self.texture_files()[0]) as opened:
            sheet = opened.convert("RGBA")
        for piece, look in gui.drawings():
            x, y = places[piece.name][look]
            buffer = io.BytesIO()
            sheet.crop((x, y, x + piece.size[0], y + piece.size[1])).save(buffer, format="PNG")
            target = folder / f"{look_name(piece.name, look)}.png"
            yield PlannedFile(target, buffer.getvalue())
            scaling = _scaling(piece)
            if scaling is not None:
                yield PlannedFile(
                    target.with_name(target.name + MCMETA_SUFFIX), json_bytes(scaling)
                )

    def models(self) -> list[PlannedFile]:
        """The places of the pieces, which the code of the screen needs."""
        gui, name, modid = self.spec.gui, self.spec.name, self.export.modid
        if gui is None:
            return []
        if self._separate:
            self.notes.append(f"draw a piece with the sprite '{modid}:{name}/<piece>'")
            return []
        self.notes.append(
            f"the game ignores {SHEETS}/{name}.json: it has the place, the size and the borders of "
            "each piece, for the code (or a library) that draws the screen"
        )
        return [self.file(sheet_data(gui), SHEETS, name)]
