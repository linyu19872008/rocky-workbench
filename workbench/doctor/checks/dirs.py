"""Catalog directory presence checks."""

from __future__ import annotations

import os
import time
from pathlib import Path

from workbench.doctor.models import CheckResult
from workbench.repos.store import Directory


def _readable(path: Path) -> bool:
    try:
        with os.scandir(path) as entries:
            next(entries, None)
    except OSError:
        return False
    return True


def check_directories(directories: list[Directory]) -> list[CheckResult]:
    results: list[CheckResult] = []
    for directory in directories:
        started = time.monotonic()
        path = Path(directory.path)
        if not path.is_dir():
            severity = "fail"
            detail = "directory does not exist"
            fix = "Fix the catalog path or re-add the directory"
        elif not _readable(path):
            severity = "fail"
            detail = "directory is not readable"
            fix = "Check filesystem permissions"
        else:
            severity = "pass"
            detail = str(path)
            fix = ""
        results.append(
            CheckResult(
                id=f"dir.{directory.id}",
                category="workspace",
                severity=severity,
                title=path.name or str(path),
                detail=detail,
                fix=fix,
                duration_ms=int((time.monotonic() - started) * 1000),
            )
        )
    if not results:
        results.append(
            CheckResult(
                id="dir.none",
                category="workspace",
                severity="skip",
                title="Directories",
                detail="catalog has no directories",
            )
        )
    return results
