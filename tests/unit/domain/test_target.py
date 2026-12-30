"""SPEC-036: which Minecraft the files are for."""

import pytest
from pydantic import ValidationError

from texture_gen.domain.target import GameTarget, rules_for
from texture_gen.errors import SpecError


def test_the_two_ends() -> None:
    old, new = rules_for("1.20.1"), rules_for("26.4.1")
    assert (old.item_definitions, old.free_rotation, old.shelf, old.gui_sprites) == (False,) * 4
    assert (new.item_definitions, new.free_rotation, new.shelf, new.gui_sprites) == (True,) * 4
    assert (old.equipment, new.equipment) == (None, "equipment")
    assert old.old_forge
    assert rules_for(None) == new


def test_between_them() -> None:
    assert rules_for("1.20.2").gui_sprites
    assert rules_for("1.21.3").equipment == "models/equipment"
    assert not rules_for("1.21.3").item_definitions
    assert rules_for("1.21.4").item_definitions
    assert not rules_for("1.21.10").free_rotation
    assert rules_for("1.21.11").free_rotation


def test_too_old_or_not_a_version() -> None:
    with pytest.raises(SpecError, match=r"1\.19\.4 is too old"):
        rules_for("1.19.4")
    with pytest.raises(ValidationError):
        GameTarget(version="forge")
