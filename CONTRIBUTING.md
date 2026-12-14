# Contributing to rigwarden

## Setup
Requirements: Linux, `git`, and [uv](https://docs.astral.sh/uv/). uv fetches the right Python
(3.13, the minimum supported version) on first use.

```sh
git clone https://github.com/josephbwagner/rigwarden.git
cd rigwarden
uv sync                      # create .venv with dev tools from uv.lock
uv run pre-commit install    # run the checks on every commit
uv run rigwarden --help
```

## Everyday commands
| Command | What it does |
|---|---|
| `uv run tools/dev.py check` | **Everything CI runs**: lint, format, mypy, tests + coverage gates, private-data guard, file hygiene, secret scan (tree + history), dependency audit. A local pass means a CI pass. |
| `uv run tools/dev.py check --offline` | The same, minus the dependency audit (the only step that always needs the network) |
| `uv run tools/dev.py fix` | Auto-fix lint issues and reformat |
| `uv run tools/dev.py test [args]` | Just pytest, e.g. `test -k cli` |
| `uv run tools/dev.py test -m radio` | Hardware tests: a real radio **into a dummy load** |

## Rules of the road
- **Runtime code is stdlib-only** (Python ≥ 3.13). Dev tools and optional extras go in
  `pyproject.toml` and are locked in `uv.lock`. Never edit `uv.lock` by hand.
- **mypy runs in `--strict` mode.** If a check is truly unreasonable, relax it for one module in a
  `[[tool.mypy.overrides]]` block with a comment giving the reason. Safety-critical modules are
  never relaxed.
- **Safety-critical modules** (listen-only, rig client, retention, setup/undo, …) are listed in
  `[tool.rigwarden.dev] safety_critical` in `pyproject.toml` and need **100% branch coverage**.
  Add a module to the list in the same PR that creates it.
- **Coverage** is at least 85% overall (branch coverage).
- **Private data never enters the repo.** Your station data lives in the git-ignored `local/`
  folder. The private-data guard blocks `local/` paths, your real callsign and coordinates, and
  anything that looks like precise coordinates or a 6-character grid. Use placeholders
  (`N0CALL`, `AA00aa`). Mark a deliberate documentation example with `privacy-ok` on that line.
  **Never run `git clean -x`**: it deletes `local/`.
- **The tool never edits other applications' config files** (see `docs/dev/DECISIONS.md`).

## Branches, commits and pull requests
- Trunk-based: short-lived branches off `master`, merged by pull request. `master` stays
  releasable, and CI must be green to merge.
- One logical change per PR. Fill in the PR template checklist.
- User-visible changes add an entry under **Unreleased** in `CHANGELOG.md`.
- Bug fixes add or update the matching `TROUBLESHOOTING.md` entry (organised by symptom).

## Versioning
[Semantic Versioning](https://semver.org/). The version lives only in `pyproject.toml`.
Between releases it carries a `.devN` suffix (e.g. `0.2.0.dev0`); release tags are plain `vX.Y.Z`.

| Bump | When |
|---|---|
| MAJOR | Breaking CLI change, or a `local/` schema change that can't be migrated automatically |
| MINOR | New features; auto-migrated schema changes; dropping a distro release that is end-of-life upstream |
| PATCH | Bug and documentation fixes only |

Renamed commands or config keys keep working, with a deprecation warning, until the next MAJOR.

## Release checklist
1. CI is green on `master`.
2. **VM tests:** `rigwarden setup → check → undo` on fresh Arch, Fedora and Debian/Ubuntu VMs;
   `/etc` and `~/.config` must be byte-for-byte identical afterwards.
3. **Hardware tests:** `uv run tools/dev.py test -m radio` with the radio into a dummy load (CAT,
   PTT, the listen-only safety suite, one live FT8 watch).
4. Update the *tested-with* versions in `deps.json` from the hardware-test machine.
5. Move **Unreleased** entries into a new `## [X.Y.Z] - YYYY-MM-DD` section in `CHANGELOG.md`,
   set `version = "X.Y.Z"` in `pyproject.toml`, run `uv lock`, and merge.
6. Tag and push: `git tag -s vX.Y.Z -m "vX.Y.Z" && git push origin vX.Y.Z`. The release workflow
   re-runs CI, checks the tag matches `pyproject.toml`, and publishes the GitHub Release from the
   changelog section.
7. Bump `pyproject.toml` to the next `.dev0` version.

## Maintenance
- **Weekly:** review Dependabot PRs (`uv.lock` and GitHub Actions).
- **Quarterly:** `uv run pre-commit autoupdate --freeze` (hooks are pinned to commit SHAs);
  review upstream releases (Hamlib, WSJT-X, JS8Call, fldigi, Pat, ardopcf) and refresh the
  tested-with versions.
- **Yearly:** review the supported-distro list and drop end-of-life releases.
