import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

import release_notes

CHANGELOG = """# Changelog

## [Unreleased]

## [1.2.0] - 2027-03-01
### Added
- Watch mode.

## [1.1.0] - 2027-02-01
### Fixed
- Something.
"""


def test_extracts_only_the_requested_section() -> None:
    section = release_notes.changelog_section(CHANGELOG, "1.2.0")
    assert section == "### Added\n- Watch mode.\n"


def test_last_section_is_extracted_to_end_of_file() -> None:
    assert release_notes.changelog_section(CHANGELOG, "1.1.0") == "### Fixed\n- Something.\n"


def test_missing_or_empty_section_is_an_error() -> None:
    with pytest.raises(ValueError, match="no non-empty section"):
        release_notes.changelog_section(CHANGELOG, "9.9.9")
    with pytest.raises(ValueError, match="no non-empty section"):
        release_notes.changelog_section(CHANGELOG, "Unreleased")


@pytest.mark.parametrize("tag", ["1.2.0", "v1.2", "v1.2.0-rc.1", "v1.2.0.dev0"])
def test_rejects_non_release_tags(tag: str) -> None:
    with pytest.raises(ValueError, match="not of the form"):
        release_notes.version_from_tag(tag)


def test_project_version_reads_pyproject() -> None:
    assert release_notes.project_version('[project]\nversion = "1.2.0"\n') == "1.2.0"


def test_main_check_version_mismatch_fails(capsys: pytest.CaptureFixture[str]) -> None:
    # The repo's own pyproject is a .dev version, so no release tag can match it.
    assert release_notes.main(["v0.0.1", "--check-version"]) == 1
    assert "pyproject.toml says" in capsys.readouterr().err
