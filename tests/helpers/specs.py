"""Small spec builders shared by the pipeline tests."""

from pathlib import Path
from typing import Any

from texture_gen.domain.spec import TextureSpec

STONE_LAYER: dict[str, Any] = {"material": "stone"}
ORE_LAYER: dict[str, Any] = {
    "shape": {"type": "ellipse", "cx": 8, "cy": 8, "rx": 3, "ry": 3},
    "material": "ore",
    "shading": "dome",
}


def block_compose(*layers: dict[str, Any], **faces: list[dict[str, Any]]) -> dict[str, Any]:
    """The ``compose`` of a noisy stone block: ``layers`` (default: stone and ore) or faces."""
    drawing = {"faces": faces} if faces else {"layers": layers or (STONE_LAYER, ORE_LAYER)}
    return {
        "materials": {
            "stone": {"color": "#79797e", "shades": 5, "pattern": "noise"},
            "ore": {"color": "#3fd4c8", "shades": 4},
        },
        **drawing,
    }


def block_spec(**overrides: Any) -> TextureSpec:
    data: dict[str, Any] = {
        "name": "cyan_ore",
        "kind": "block",
        "mode": "compose",
        "seed": 42,
        "compose": block_compose(),
    }
    return TextureSpec.model_validate(data | overrides)


def item_reference_spec(path: Path, **overrides: Any) -> TextureSpec:
    data: dict[str, Any] = {
        "name": "ember_sword",
        "kind": "item",
        "mode": "reference",
        "reference": {"path": str(path)},
        "palette": {"extract": True},
    }
    return TextureSpec.model_validate(data | overrides)


def block_reference_spec(path: Path, **overrides: Any) -> TextureSpec:
    data: dict[str, Any] = {
        "name": "mossy_block",
        "kind": "block",
        "mode": "reference",
        "reference": {"path": str(path)},
        "palette": {"extract": True},
    }
    return TextureSpec.model_validate(data | overrides)
