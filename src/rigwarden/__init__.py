"""rigwarden: offline-first Linux HF station toolkit."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("rigwarden")
except PackageNotFoundError:  # pragma: no cover - only when run from an uninstalled tree
    __version__ = "0+unknown"
