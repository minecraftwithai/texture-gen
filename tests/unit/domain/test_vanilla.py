"""``mode='vanilla'`` in the spec (SPEC-016)."""

from typing import Any

import pytest
from pydantic import ValidationError

from texture_gen.domain.spec import TextureSpec
from texture_gen.domain.types import Mode
from texture_gen.domain.vanilla import RecolorSpec, VanillaSpec

RUBY_ORE: dict[str, Any] = {
    "name": "ruby_ore",
    "kind": "block",
    "mode": "vanilla",
    "vanilla": {
        "texture": "block/diamond_ore",
        "base": "block/stone",
        "recolor": [{"to": "#d01c3a"}],
    },
}


def test_ruby_ore_spec() -> None:
    spec = TextureSpec.model_validate(RUBY_ORE)
    assert spec.mode is Mode.VANILLA
    assert spec.vanilla is not None
    assert spec.vanilla.recolor == (RecolorSpec(to="#d01c3a"),)  # type: ignore[arg-type]
    assert spec.vanilla.recolor[0].source == "auto"
    assert spec.vanilla.version is None


def test_vanilla_mode_requires_vanilla() -> None:
    data = {k: v for k, v in RUBY_ORE.items() if k != "vanilla"}
    with pytest.raises(ValidationError, match="requires 'vanilla'"):
        TextureSpec.model_validate(data)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("faces", {"all": {"generator": "stone"}}),
        ("reference", {"path": "a.png"}),
    ],
)
def test_other_mode_fields_are_refused(field: str, value: object) -> None:
    with pytest.raises(ValidationError, match=field):
        TextureSpec.model_validate({**RUBY_ORE, field: value})


def test_shape_is_refused_for_vanilla_items() -> None:
    data = {**RUBY_ORE, "kind": "item", "shape": {"template": "sword"}}
    with pytest.raises(ValidationError, match="shape"):
        TextureSpec.model_validate(data)


def test_vanilla_is_refused_in_other_modes() -> None:
    data = {
        "name": "stone",
        "kind": "block",
        "mode": "describe",
        "faces": {"all": {"generator": "stone"}},
        "vanilla": RUBY_ORE["vanilla"],
    }
    with pytest.raises(ValidationError, match="'vanilla' is only used with mode='vanilla'"):
        TextureSpec.model_validate(data)


@pytest.mark.parametrize("texture", ["diamond_ore", "blocks/stone", "block/../x", "Block/Stone"])
def test_texture_names_are_checked(texture: str) -> None:
    with pytest.raises(ValidationError):
        VanillaSpec(texture=texture, recolor=(RecolorSpec(to="#d01c3a"),))  # type: ignore[arg-type]


def test_recolor_needs_at_least_one_rule() -> None:
    with pytest.raises(ValidationError):
        VanillaSpec(texture="block/stone", recolor=())


def test_source_accepts_a_color() -> None:
    rule = RecolorSpec.model_validate({"source": "#4AEDD9", "to": "#d01c3a"})
    assert rule.source == "#4aedd9" or getattr(rule.source, "root", None) == "#4aedd9"
