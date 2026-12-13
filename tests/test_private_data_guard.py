import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

import private_data_guard as guard


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    (tmp_path / "docs").mkdir()
    return tmp_path


def write(root: Path, rel: str, text: str) -> str:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return rel


def test_local_paths_are_always_refused(repo: Path) -> None:
    rel = write(repo, "local/station.json", "{}")
    findings = guard.scan([rel], root=repo)
    assert [f.reason for f in findings] == ["files under local/ must never be committed"]


def test_clean_file_passes(repo: Path) -> None:
    rel = write(repo, "docs/a.md", "Callsign N0CALL, grid AA00aa, version 1.2.3, 0.0,0.0\n")
    assert guard.scan([rel], root=repo) == []


def test_high_precision_coordinates_are_flagged(repo: Path) -> None:
    rel = write(repo, "docs/a.md", "home is 38.8977, -77.0365\n")  # privacy-ok: test fixture
    assert [f.reason for f in guard.scan([rel], root=repo)] == ["high-precision coordinates"]


def test_low_precision_numbers_are_not_coordinates(repo: Path) -> None:
    rel = write(repo, "docs/a.md", "ratio 1.5, 2.25 and version 4.6.2\n")
    assert guard.scan([rel], root=repo) == []


def test_grid6_is_flagged_but_grid4_is_fine(repo: Path) -> None:
    rel = write(repo, "docs/a.md", "on air FM18, precise FM18lv\n")  # privacy-ok: test fixture
    findings = guard.scan([rel], root=repo)
    assert [f.reason for f in findings] == ["6-character grid square 'FM18lv'"]  # privacy-ok


def test_override_marker_exempts_heuristics(repo: Path) -> None:
    rel = write(repo, "docs/a.md", "example grid FM18lv <!-- privacy-ok -->\n")
    assert guard.scan([rel], root=repo) == []


def test_personal_values_are_blocked_even_with_marker(repo: Path) -> None:
    station = {"callsign": "K1XYZ", "profiles": {"home": {"lat": 38.123, "lon": -77.456}}}
    write(repo, "local/station.json", json.dumps(station))
    rel = write(repo, "docs/a.md", "73 de K1XYZ privacy-ok\nnear -77.46 west\n")
    findings = guard.scan([rel], root=repo)
    assert [(f.line, f.reason) for f in findings] == [
        (1, "contains a personal value from local/"),
        (2, "contains a personal value from local/"),
    ]


def test_placeholder_callsign_in_local_is_ignored(repo: Path) -> None:
    write(repo, "local/station.json", json.dumps({"callsign": "N0CALL", "lat": 0}))
    assert guard.personal_values(repo / "local") == set()


def test_binary_files_are_skipped(repo: Path) -> None:
    (repo / "fixture.wav").write_bytes(b"RIFF\0\0FM18lv")
    assert guard.scan(["fixture.wav"], root=repo) == []


def test_main_exit_codes(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    rel = write(repo, "docs/a.md", "FM18lv\n")  # privacy-ok: test fixture
    monkeypatch.setattr(guard, "REPO_ROOT", repo)
    original_scan = guard.scan
    monkeypatch.setattr(guard, "scan", lambda paths: original_scan(paths, root=repo))
    assert guard.main([rel]) == 1
    clean = write(repo, "docs/b.md", "nothing here\n")
    assert guard.main([clean]) == 0
