"""Small test helpers shared by the Windows and POSIX test suites."""

from __future__ import annotations

import os
import shutil
import stat
import sys
import time
from pathlib import Path


def _make_writable(func, path: str) -> None:
    try:
        os.chmod(path, stat.S_IWRITE)
        func(path)
    except OSError:
        pass


def _onexc(func, path, exc) -> None:
    _make_writable(func, path)


def _onerror(func, path, exc_info) -> None:
    _make_writable(func, path)


def remove_tree(path: Path) -> None:
    """Remove a temporary tree even when Git created read-only objects on Windows."""
    for attempt in range(3):
        try:
            if sys.version_info >= (3, 12):
                shutil.rmtree(path, onexc=_onexc)
            else:
                shutil.rmtree(path, onerror=_onerror)
            return
        except FileNotFoundError:
            return
        except OSError:
            if attempt == 2:
                shutil.rmtree(path, ignore_errors=True)
                return
            time.sleep(0.1)
