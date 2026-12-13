"""Embedded 3×5 bitmap font (SPEC-009)."""

import numpy as np
import pytest

from texture_gen.core.preview import render_text
from texture_gen.core.preview.font import GLYPHS
from texture_gen.errors import GenerationError

REQUIRED = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ #×-_().:/"


def test_font_has_every_required_character() -> None:
    assert set(REQUIRED) <= set(GLYPHS)


def test_glyphs_are_3x5_and_distinct() -> None:
    shapes = {}
    for char, rows in GLYPHS.items():
        assert len(rows) == 5, char
        assert all(len(r) == 3 and set(r) <= {"#", "."} for r in rows), char
        shapes[char] = rows
    non_blank = [rows for c, rows in shapes.items() if c != " "]
    assert len({tuple(r) for r in non_blank}) == len(non_blank)


def test_text_size_and_scale() -> None:
    assert render_text("0").shape == (5, 3, 4)
    assert render_text("15").shape == (5, 7, 4)
    assert render_text("15", scale=2).shape == (10, 14, 4)
    assert render_text("").shape == (5, 0, 4)


def test_text_is_colored_with_binary_alpha() -> None:
    out = render_text("A#", color=(10, 20, 30))
    assert set(np.unique(out[..., 3]).tolist()) == {0, 255}
    assert np.all(out[out[..., 3] == 255][:, :3] == (10, 20, 30))


def test_glyph_pixels_match_the_table() -> None:
    out = render_text("7", scale=2)
    mask = out[::2, ::2, 3] == 255
    expected = np.array([[c == "#" for c in row] for row in GLYPHS["7"]])
    np.testing.assert_array_equal(mask, expected)


def test_lowercase_is_uppercased() -> None:
    np.testing.assert_array_equal(render_text("top"), render_text("TOP"))


def test_unknown_character_is_reported() -> None:
    with pytest.raises(GenerationError, match="'@'"):
        render_text("A@B")
