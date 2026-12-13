"""Path policy of the MCP server (SPEC-013, CA4)."""

from pathlib import Path

import pytest

from texture_gen.adapters.mcp.paths import PathPolicy
from texture_gen.errors import SpecError


@pytest.fixture
def policy(tmp_path: Path) -> PathPolicy:
    (tmp_path / "work").mkdir()
    (tmp_path / "home").mkdir()
    return PathPolicy(workdir=tmp_path / "work", allowed=(tmp_path / "work", tmp_path / "home"))


def test_relative_paths_start_at_the_workdir(policy: PathPolicy, tmp_path: Path) -> None:
    assert policy.check(Path("ore/ore.png")) == tmp_path / "work" / "ore" / "ore.png"


def test_paths_inside_allowed_dirs_pass(policy: PathPolicy, tmp_path: Path) -> None:
    assert policy.check(tmp_path / "home" / "refs" / "a.png") == tmp_path / "home/refs/a.png"


@pytest.mark.parametrize("raw", ["../outside.png", "../work/../../x.png", "/etc/passwd"])
def test_paths_outside_are_refused(policy: PathPolicy, raw: str) -> None:
    with pytest.raises(SpecError, match="TEXGEN_ALLOWED_DIRS"):
        policy.check(Path(raw))


def test_symlinks_out_of_the_allowed_dirs_are_refused(policy: PathPolicy, tmp_path: Path) -> None:
    secret = tmp_path / "secret.png"
    secret.write_bytes(b"x")
    link = tmp_path / "home" / "link.png"
    link.symlink_to(secret)
    with pytest.raises(SpecError, match="not allowed"):
        policy.check(link)


def test_from_env(tmp_path: Path) -> None:
    env = {
        "TEXGEN_WORKDIR": str(tmp_path / "w"),
        "TEXGEN_ALLOWED_DIRS": f"{tmp_path / 'a'}:{tmp_path / 'b'}:",
    }
    policy = PathPolicy.from_env(env)
    assert policy.workdir == tmp_path / "w"
    assert policy.allowed == (tmp_path / "w", tmp_path / "a", tmp_path / "b")


def test_from_env_defaults(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    policy = PathPolicy.from_env({})
    assert policy.workdir == tmp_path / "texture-gen-out"
    assert policy.allowed == (tmp_path / "texture-gen-out", tmp_path)
