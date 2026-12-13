"""Developer task runner. CI runs exactly `check`, so a local pass means a CI pass.

Usage:
    uv run tools/dev.py check [--offline]   # everything: lint, format, types, tests, audits
    uv run tools/dev.py fix                 # auto-fix lint issues and reformat
    uv run tools/dev.py test [PYTEST ARGS]  # tests only, e.g. `test -k cli` or `test -m radio`

`--offline` skips only the dependency audit, which always queries a vulnerability
database. Everything else works offline once pre-commit has installed its hooks.
"""

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import tomllib
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
PYPROJECT = REPO_ROOT / "pyproject.toml"

# Hooks that `check` already runs as explicit steps; skipped in the hygiene step.
EXPLICIT_HOOKS = ("ruff-check", "ruff-format", "mypy", "pytest-fast", "private-data-guard")

Step = tuple[str, Callable[[], bool]]


def run(cmd: Sequence[str], *, env: Mapping[str, str] | None = None) -> bool:
    print(f"$ {' '.join(cmd)}", flush=True)
    full_env = {**os.environ, **env} if env else None
    return subprocess.run(cmd, cwd=REPO_ROOT, env=full_env, check=False).returncode == 0


def safety_critical_modules() -> list[str]:
    config = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))
    modules: list[str] = config["tool"]["rigwarden"]["dev"]["safety_critical"]
    return modules


def step_safety_coverage() -> bool:
    modules = safety_critical_modules()
    if not modules:
        print("(no safety-critical modules registered yet)")
        return True
    missing = [m for m in modules if not (REPO_ROOT / m).is_file()]
    if missing:
        print(f"safety_critical lists paths that do not exist: {missing}", file=sys.stderr)
        return False
    return run(["coverage", "report", f"--include={','.join(modules)}", "--fail-under=100"])


def tracked_files(*patterns: str) -> list[Path]:
    result = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", *patterns],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    return [REPO_ROOT / line for line in result.stdout.splitlines() if line]


def step_systemd_units() -> bool:
    units = tracked_files("system/*.service", "system/*.timer")
    if not units:
        print("(no systemd units yet)")
        return True
    if shutil.which("systemd-analyze") is None:
        print("systemd-analyze not found; skipping")
        return True
    return run(["systemd-analyze", "verify", "--user", *map(str, units)])


def step_file_hygiene() -> bool:
    """pre-commit's file checks (JSON/TOML/YAML parse, whitespace, large files, staged secrets)."""
    return run(["pre-commit", "run", "--all-files"], env={"SKIP": ",".join(EXPLICIT_HOOKS)})


def step_secret_scan() -> bool:
    tree = run(["pre-commit", "run", "gitleaks-tree", "--hook-stage", "manual", "--all-files"])
    history = run(
        ["pre-commit", "run", "gitleaks-history", "--hook-stage", "manual", "--all-files"]
    )
    return tree and history


def step_pip_audit() -> bool:
    with tempfile.TemporaryDirectory() as tmp:
        reqs = Path(tmp) / "requirements.txt"
        exported = run(
            [
                "uv",
                "export",
                "--quiet",
                "--locked",
                "--all-groups",
                "--all-extras",
                "--no-emit-project",
                "--format",
                "requirements.txt",
                "--output-file",
                str(reqs),
            ]
        )
        return exported and run(["pip-audit", "--strict", "--disable-pip", "-r", str(reqs)])


def check_steps(offline: bool) -> list[Step]:
    steps: list[Step] = [
        ("lint (ruff)", lambda: run(["ruff", "check", "."])),
        ("format (ruff)", lambda: run(["ruff", "format", "--check", "."])),
        ("types (mypy --strict)", lambda: run(["mypy"])),
        ("tests + coverage (pytest)", lambda: run(["pytest", "--cov", "--cov-report=term"])),
        ("safety-critical coverage = 100%", step_safety_coverage),
        ("private-data guard", lambda: run([sys.executable, "tools/private_data_guard.py"])),
        ("systemd units verify", step_systemd_units),
        ("file hygiene (pre-commit)", step_file_hygiene),
        ("secret scan (gitleaks: tree + history)", step_secret_scan),
    ]
    if offline:
        print("--offline: skipping the dependency audit")
    else:
        steps.append(("dependency audit (pip-audit)", step_pip_audit))
    return steps


def cmd_check(offline: bool) -> int:
    failed: list[str] = []
    for name, step in check_steps(offline):
        print(f"\n=== {name} ===", flush=True)
        if not step():
            failed.append(name)
    print()
    if failed:
        print("FAILED: " + ", ".join(failed), file=sys.stderr)
        return 1
    print("All checks passed.")
    return 0


def cmd_fix() -> int:
    ok = run(["ruff", "check", "--fix", "."])
    ok = run(["ruff", "format", "."]) and ok
    return 0 if ok else 1


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="tools/dev.py", description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    check = sub.add_parser("check", help="run every check CI runs")
    check.add_argument("--offline", action="store_true", help="skip the dependency audit")
    sub.add_parser("fix", help="auto-fix lint issues and reformat")
    sub.add_parser("test", help="run pytest; extra arguments are passed through")
    args, extra = parser.parse_known_args(argv)

    if args.command == "check":
        return cmd_check(args.offline)
    if args.command == "fix":
        return cmd_fix()
    return 0 if run(["pytest", *extra]) else 1


if __name__ == "__main__":
    sys.exit(main())
