"""Block commits that would leak private station data into this public repo.

Usage:
    uv run tools/private_data_guard.py [FILE ...]   # check the given files
    uv run tools/private_data_guard.py              # check every tracked/unignored file

Three checks:
1. Any path under local/ is refused outright (that folder is private by design).
2. Exact personal values found in local/*.json (callsigns, coordinates) are refused
   anywhere in the repo. This check has no override.
3. Heuristics refuse high-precision coordinate pairs and 6-character Maidenhead
   grid squares. A line containing the marker "privacy-ok" is exempt from the
   heuristics only, for deliberate documentation examples.
"""

import json
import re
import subprocess
import sys
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
LOCAL_DIR = "local"
OVERRIDE_MARKER = "privacy-ok"

# Placeholder values that templates and docs may use freely.
PLACEHOLDER_CALLSIGNS = frozenset({"N0CALL", "NOCALL"})
PLACEHOLDER_GRIDS = frozenset({"AA00aa", "AA00AA"})

# Decimal lat,lon with at least 4 decimals each (about 10 m precision).
COORD_PAIR = re.compile(r"(?<![\w.])(-?\d{1,2}\.\d{4,})\s*,\s*(-?\d{1,3}\.\d{4,})(?![\w.])")
# 6-character Maidenhead locator, e.g. "AA00aa" (subsquare precision, about 5 x 2.5 km).
GRID6 = re.compile(r"(?<![A-Za-z0-9])[A-R]{2}[0-9]{2}[a-x]{2}(?![A-Za-z0-9])")

BINARY_SNIFF_BYTES = 8192


@dataclass(frozen=True)
class Finding:
    path: str
    line: int
    reason: str

    def __str__(self) -> str:
        location = f"{self.path}:{self.line}" if self.line else self.path
        return f"{location}: {self.reason}"


def personal_values(local_dir: Path) -> set[str]:
    """Collect callsigns and coordinates from the private local/*.json files."""
    values: set[str] = set()
    if not local_dir.is_dir():
        return values
    for json_file in sorted(local_dir.glob("*.json")):
        try:
            data = json.loads(json_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        values.update(_walk_personal(data))
    return {v for v in values if v and v.upper() not in PLACEHOLDER_CALLSIGNS}


def _walk_personal(node: object) -> Iterator[str]:
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "callsign" and isinstance(value, str):
                yield value.strip()
            elif (
                key in {"lat", "lon"}
                and isinstance(value, int | float)
                and not isinstance(value, bool)
                and value != 0
            ):
                # Two decimals (about 1 km) is already identifying.
                yield f"{value:.2f}"
            else:
                yield from _walk_personal(value)
    elif isinstance(node, list):
        for item in node:
            yield from _walk_personal(item)


def check_file(rel_path: str, text: str, personal: set[str]) -> list[Finding]:
    findings: list[Finding] = []
    for number, line in enumerate(text.splitlines(), start=1):
        findings.extend(
            Finding(rel_path, number, f"contains a personal value from {LOCAL_DIR}/")
            for value in personal
            if value in line
        )
        if OVERRIDE_MARKER in line:
            continue
        for match in COORD_PAIR.finditer(line):
            lat, lon = float(match.group(1)), float(match.group(2))
            if abs(lat) <= 90 and abs(lon) <= 180 and (lat, lon) != (0.0, 0.0):
                findings.append(Finding(rel_path, number, "high-precision coordinates"))
        for match in GRID6.finditer(line):
            if match.group(0) not in PLACEHOLDER_GRIDS:
                findings.append(
                    Finding(rel_path, number, f"6-character grid square {match.group(0)!r}")
                )
    return findings


def read_text(path: Path) -> str | None:
    """Return file text, or None for binary/unreadable files."""
    try:
        raw = path.read_bytes()
    except OSError:
        return None
    if b"\0" in raw[:BINARY_SNIFF_BYTES]:
        return None
    return raw.decode("utf-8", errors="replace")


def repo_files() -> list[str]:
    result = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    return [line for line in result.stdout.splitlines() if line]


def scan(paths: Iterable[str], root: Path = REPO_ROOT) -> list[Finding]:
    personal = personal_values(root / LOCAL_DIR)
    findings: list[Finding] = []
    for rel in paths:
        rel_path = Path(rel)
        if rel_path.parts and rel_path.parts[0] == LOCAL_DIR:
            findings.append(Finding(rel, 0, f"files under {LOCAL_DIR}/ must never be committed"))
            continue
        text = read_text(root / rel_path)
        if text is not None:
            findings.extend(check_file(rel, text, personal))
    return findings


def main(argv: list[str]) -> int:
    paths = argv or repo_files()
    findings = scan(paths)
    for finding in findings:
        print(f"private-data-guard: {finding}", file=sys.stderr)
    if findings:
        print(
            f"\n{len(findings)} problem(s). Move private data into {LOCAL_DIR}/, use placeholders "
            f"(N0CALL, AA00aa), or mark a deliberate doc example with '{OVERRIDE_MARKER}'.",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
