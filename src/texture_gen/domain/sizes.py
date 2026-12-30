"""Texture sizes: any is accepted, the ones Minecraft uses come first (SPEC-026)."""

from texture_gen.domain.types import TextureKind

MAX_SIZE = 4096
"""Largest texture side: the largest PNG the tool can read back (a technical ceiling, no rule)."""
GAME_SIZES: dict[TextureKind, tuple[int, ...]] = {
    TextureKind.ITEM: (16, 32),
    TextureKind.BLOCK: (16, 32, 64),
    TextureKind.PARTICLE: (8, 16, 32),
}
"""Sizes of the game's own item and block textures (counted in Minecraft 26.4.1)."""
LARGE_SIZE = 128
"""Above this a texture stops looking like part of the game (high resolution packs)."""
MIP_STEP = 16
"""A block whose side is not a multiple of this lowers the distant quality of every block."""


def nearest_game_size(kind: TextureKind, size: int) -> int:
    """The game's size closest to ``size`` for a flat texture (ties: the larger one)."""
    return min(GAME_SIZES[kind], key=lambda known: (abs(known - size), -known))
