"""SPEC-042: texts are as wide as in the game."""

import os
from pathlib import Path

import numpy as np
import pytest

from helpers.screen import small_font
from texture_gen.core.screen import GameFont
from texture_gen.infra.vanilla import VanillaLibrary

GAME = Path(os.environ.get("TEXGEN_TEST_1_20_1", "/nonexistent"))


def test_width_counts_the_empty_column() -> None:
    font = GameFont(small_font())
    assert font.width("a") == 6
    assert font.width("il a") == 2 + 3 + 4 + 6
    assert font.size(["ab", "i"]) == (12, 17)
    assert font.width("?") == 6
    assert not font.knows("?")


def test_words_go_to_the_next_line() -> None:
    font = GameFont(small_font())
    assert font.lines("ab ab ab", 28) == ["ab ab", "ab"]
    assert font.lines("ab\nab ab") == ["ab", "ab ab"]
    assert font.lines("aaaaaaaaaa a", 20) == ["aaaaaaaaaa", "a"]


def test_letters_stand_on_the_same_line() -> None:
    img = np.zeros((20, 20, 4), dtype=np.uint8)
    GameFont(small_font()).write(img, ["áa"], (0, 5), (255, 0, 0))
    rows = [np.flatnonzero(img[:, column, 0]) for column in (0, 6)]
    assert (rows[0][0], rows[0][-1]) == (2, 11)
    assert (rows[1][0], rows[1][-1]) == (5, 11)


def test_what_leaves_the_image_is_cut() -> None:
    img = np.zeros((6, 6, 4), dtype=np.uint8)
    GameFont(small_font()).write(img, ["aaa"], (-3, -4), (255, 0, 0))
    assert img[..., 0].any()


# --- CA2 -------------------------------------------------------------------------------------
@pytest.mark.skipif(not GAME.is_file(), reason="needs the 1.20.1 jar")
def test_widths_of_the_game(tmp_path: Path) -> None:
    font = GameFont(VanillaLibrary(GAME.parents[2], tmp_path).read_font("1.20.1"))
    # The widths of the game's own text, known to whoever centers a title by hand.
    widths = {" ": 4, "i": 2, "l": 3, "t": 4, "I": 4, "k": 5, "f": 5, "a": 6, "M": 6, "0": 6}
    widths |= {".": 2, ":": 2, "@": 7, "ã": 6, "ç": 6, "é": 6, "Á": 6}
    assert {char: font.width(char) for char in widths} == widths
    assert font.width("Pontos: 3") == 6 * 3 + 4 + 6 * 2 + 2 + 4 + 6
