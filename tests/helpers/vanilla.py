"""A synthetic Minecraft install: fake client jars with made-up textures (no Mojang assets)."""

import hashlib
import io
import json
import zipfile
from pathlib import Path

import numpy as np

from fixtures.images import rgba_of, smooth_noise_block
from texture_gen.domain.types import RGBAImage

GRAY = ("#5a5a5a", "#6f6f6f", "#7f7f7f", "#8f8f8f", "#a0a0a0")
CYAN = ("#0e3f3a", "#1aa39a", "#4aedd9", "#a1fbe8")
BROWN = ("#3b2a14", "#684e1e", "#896727")
ORE_PIXELS = {  # (y, x): tone index in CYAN, dark outline to highlight
    (3, 3): 0, (3, 4): 1, (4, 3): 1, (4, 4): 2, (4, 5): 3, (5, 4): 2, (5, 5): 1,
    (10, 10): 0, (10, 11): 2, (11, 10): 3, (11, 11): 1, (12, 11): 0,
}  # fmt: skip


def fake_stone() -> RGBAImage:
    return smooth_noise_block(GRAY, size=16, seed=1)


def fake_ore() -> RGBAImage:
    img = fake_stone().copy()
    for (y, x), tone in ORE_PIXELS.items():
        img[y, x] = rgba_of(CYAN[tone])
    return img


def fake_sword() -> RGBAImage:
    """Cyan blade from the top right, brown handle at the bottom left, transparent elsewhere."""
    img = np.zeros((16, 16, 4), dtype=np.uint8)
    for i in range(4, 14):
        img[15 - i, i] = rgba_of(CYAN[2])
        img[15 - i, i - 1] = rgba_of(CYAN[1])
        img[14 - i, i] = rgba_of(CYAN[0])
    for i in range(1, 4):
        img[15 - i, i] = rgba_of(BROWN[1])
        img[15 - i, i - 1] = rgba_of(BROWN[0])
    img[12, 3] = rgba_of(BROWN[2])
    return img


def fake_animation() -> RGBAImage:
    frames = [fake_stone(), fake_ore()]
    return np.concatenate(frames, axis=0)


DEFAULT_TEXTURES = {
    "block/stone": fake_stone,
    "block/diamond_ore": fake_ore,
    "block/sea_lantern": fake_animation,
    "item/diamond_sword": fake_sword,
}


def png_bytes(img: RGBAImage) -> bytes:
    from PIL import Image  # noqa: PLC0415

    buffer = io.BytesIO()
    Image.fromarray(img).save(buffer, format="PNG")
    return buffer.getvalue()


def jar_bytes(textures: dict[str, RGBAImage] | None = None) -> bytes:
    textures = textures or {name: make() for name, make in DEFAULT_TEXTURES.items()}
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as jar:
        jar.writestr("version.json", "{}")
        for name, img in textures.items():
            jar.writestr(f"assets/minecraft/textures/{name}.png", png_bytes(img))
        jar.writestr("assets/minecraft/textures/block/sea_lantern.png.mcmeta", "{}")
    return buffer.getvalue()


def sha1(data: bytes) -> str:
    return hashlib.sha1(data, usedforsecurity=False).hexdigest()


def version_json(version: str, release_time: str, kind: str, data: bytes) -> dict[str, object]:
    return {
        "id": version,
        "type": kind,
        "releaseTime": release_time,
        "downloads": {
            "client": {
                "url": f"https://piston-data.mojang.com/v1/objects/{sha1(data)}/client.jar",
                "sha1": sha1(data),
                "size": len(data),
            }
        },
    }


def install(  # noqa: PLR0913
    root: Path,
    version: str,
    release_time: str,
    kind: str = "release",
    *,
    jar: bool = True,
    data: bytes | None = None,
) -> bytes:
    """Write ``versions/<version>/<version>.json`` (and the jar) under ``root``.

    Returns:
        The jar bytes.
    """
    data = data if data is not None else jar_bytes()
    folder = root / "versions" / version
    folder.mkdir(parents=True, exist_ok=True)
    meta = version_json(version, release_time, kind, data)
    (folder / f"{version}.json").write_text(json.dumps(meta), encoding="utf-8")
    if jar:
        (folder / f"{version}.jar").write_bytes(data)
    return data
