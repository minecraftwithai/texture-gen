"""Compose specs shared by the SPEC-018 tests: a ruby gem item and a cracked stone block."""

from typing import Any

from texture_gen.domain.spec import TextureSpec

RUBY = "#b3283a"
STONE = "#7a7a7a"

GEM_ITEM: dict[str, Any] = {
    "name": "ruby_gem",
    "kind": "item",
    "mode": "compose",
    "seed": 3,
    "compose": {
        "materials": {
            "ruby": {"color": RUBY, "shades": 4, "hue_shift": 0.03},
            "shine": {"color": "#f4a0aa", "shades": 2, "hue_shift": 0.0},
        },
        "layers": [
            {"shape": {"type": "ellipse", "cx": 8, "cy": 8, "rx": 5.5, "ry": 6.5},
             "material": "ruby", "shading": "dome"},
            {"shape": {"type": "pixels", "points": [[6, 5], [6, 6], [7, 5]]}, "material": "shine"},
        ],
    },
}  # fmt: skip

STONE_BLOCK: dict[str, Any] = {
    "name": "ruby_bricks",
    "kind": "block",
    "mode": "compose",
    "seed": 5,
    "compose": {
        "materials": {
            "stone": {"color": STONE, "shades": 4, "pattern": "vanilla:block/stone"},
            "ruby": {"color": RUBY, "shades": 3, "hue_shift": 0.03, "pattern": "noise"},
        },
        "layers": [
            {"material": "stone"},
            {"shape": {"type": "rect", "x": 4, "y": 4, "width": 8, "height": 8},
             "material": "ruby", "shading": "bevel"},
        ],
    },
}  # fmt: skip


def compose_spec(data: dict[str, Any], **overrides: Any) -> TextureSpec:
    return TextureSpec.model_validate(data | overrides)
