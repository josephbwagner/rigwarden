# Changelog

All notable changes to rigwarden are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project
uses [Semantic Versioning](https://semver.org/spec/v2.0.0.html) (see `CONTRIBUTING.md` for what
counts as MAJOR, MINOR and PATCH).

## [Unreleased]

### Added
- Development toolchain: uv project, ruff, mypy (strict), pytest + coverage gates, pip-audit,
  gitleaks, private-data guard, pre-commit hooks and `tools/dev.py`.
- GitHub Actions CI (quality job + Arch/Fedora/Debian/Ubuntu test matrix), tag-driven release
  workflow and Dependabot.
- Issue forms (bug, feature) and pull request template.
- Developer documentation: requirements, design, decisions and implementation plan in
  `docs/dev/`, with the original planning document archived.
