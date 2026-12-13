"""Allow `python -m rigwarden`, which works even when the venv is missing or broken."""

import sys

from rigwarden.cli import main

sys.exit(main())
