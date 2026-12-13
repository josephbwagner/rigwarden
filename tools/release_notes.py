"""Release helpers used by .github/workflows/release.yml (stdlib only).

python3 tools/release_notes.py vX.Y.Z                  # print that CHANGELOG.md section
python3 tools/release_notes.py --check-version vX.Y.Z  # fail unless pyproject matches
"""

import argparse
import re
import sys
import tomllib
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
TAG = re.compile(r"^v(\d+\.\d+\.\d+)$")
HEADING = re.compile(r"^## \[(?P<version>[^\]]+)\]")


def version_from_tag(tag: str) -> str:
    match = TAG.match(tag)
    if not match:
        raise ValueError(f"tag {tag!r} is not of the form vX.Y.Z")
    return match.group(1)


def changelog_section(changelog: str, version: str) -> str:
    lines: list[str] = []
    inside = False
    for line in changelog.splitlines():
        heading = HEADING.match(line)
        if heading:
            if inside:
                break
            inside = heading.group("version") == version
            continue
        if inside:
            lines.append(line)
    body = "\n".join(lines).strip()
    if not body:
        raise ValueError(f"CHANGELOG.md has no non-empty section for [{version}]")
    return body + "\n"


def project_version(pyproject: str) -> str:
    version: str = tomllib.loads(pyproject)["project"]["version"]
    return version


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tag")
    parser.add_argument("--check-version", action="store_true")
    args = parser.parse_args(argv)
    try:
        version = version_from_tag(args.tag)
        if args.check_version:
            declared = project_version((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
            if declared != version:
                raise ValueError(f"tag says {version} but pyproject.toml says {declared}")
            print(f"version {version} OK")
        else:
            changelog = (REPO_ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
            sys.stdout.write(changelog_section(changelog, version))
    except ValueError as err:
        print(f"release: {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
