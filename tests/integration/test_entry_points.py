"""CA4: the ``texgen`` and ``texgen-mcp`` console scripts resolve and print help.

The entry points are loaded from the installed distribution metadata (the same mapping the
``.exe`` launchers use), so the test does not depend on running launcher executables.
"""

import sys
from importlib.metadata import entry_points

import pytest
from typer.testing import CliRunner

import texture_gen
from texture_gen.adapters.cli.app import app


@pytest.mark.parametrize("script", ["texgen", "texgen-mcp"])
def test_console_script_help(
    script: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (entry_point,) = entry_points(group="console_scripts", name=script)
    main = entry_point.load()
    monkeypatch.setattr(sys, "argv", [script, "--help"])

    with pytest.raises(SystemExit) as exit_info:
        main()

    assert exit_info.value.code in (0, None)
    assert "usage" in capsys.readouterr().out.lower()


def test_texgen_version() -> None:
    result = CliRunner().invoke(app, ["--version"])
    assert result.exit_code == 0
    assert texture_gen.__version__ in result.output
