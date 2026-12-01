#!/usr/bin/env python3
"""Validate workbench.__version__ and, on tag builds, that the tag matches it."""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from workbench import __version__  # noqa: E402

SEMVER = re.compile(
    r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$"
)


def main() -> int:
    if SEMVER.fullmatch(__version__) is None:
        print(f"workbench.__version__ is not SemVer: {__version__!r}", file=sys.stderr)
        return 1
    tag = os.environ.get("GITHUB_REF_NAME", "")
    if tag.startswith("v") and tag[1:] != __version__:
        print(f"tag {tag!r} does not match workbench.__version__ {__version__!r}", file=sys.stderr)
        return 1
    print(f"version {__version__} OK (tag {tag or 'none'})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
