import runpy

import pytest


def test_python_dash_m_entry_point(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """`python -m rigwarden` is the recovery path when the venv is broken; keep it working."""
    monkeypatch.setattr("sys.argv", ["rigwarden", "--version"])
    with pytest.raises(SystemExit) as exc:
        runpy.run_module("rigwarden", run_name="__main__")
    assert exc.value.code == 0
    assert "rigwarden" in capsys.readouterr().out
