import sys
import types
from typing import Any

import numpy as np
import pytest
from PIL import Image

from fixtures.images import red_circle_on_white
from texture_gen.errors import ReferenceImageError
from texture_gen.infra.rembg_remover import RembgRemover


# --- CA6 -------------------------------------------------------------------------------------
def test_missing_extra_explains_how_to_install(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "rembg", None)  # makes `import rembg` fail
    with pytest.raises(ReferenceImageError, match=r"uv sync --extra bg") as excinfo:
        RembgRemover()
    assert "border_flood" in str(excinfo.value)


def test_uses_rembg_session_when_installed(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: dict[str, Any] = {}

    def new_session(model: str) -> str:
        calls["model"] = model
        return "session"

    def remove(image: Image.Image, session: str) -> Image.Image:
        calls["session"] = session
        out = image.convert("RGBA")
        out.putalpha(0)
        return out

    fake = types.ModuleType("rembg")
    fake.new_session = new_session  # type: ignore[attr-defined]
    fake.remove = remove  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "rembg", fake)

    remover = RembgRemover(model="isnet-general-use")
    out = remover(red_circle_on_white(8))
    assert calls == {"model": "isnet-general-use", "session": "session"}
    assert out.shape == (8, 8, 4)
    assert out.dtype == np.uint8
    assert np.all(out[..., 3] == 0)
