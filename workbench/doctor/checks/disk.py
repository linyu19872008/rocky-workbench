"""Disk-space checks grouped by file system, not by directory."""

from __future__ import annotations

import os
import shutil
import time
from pathlib import Path

from workbench.doctor.models import CheckResult


def _volume_label(path: Path) -> str:
    if os.name == "nt":
        return path.anchor or str(path)
    parts = path.parts
    if len(parts) >= 3 and parts[1] in {"Volumes", "mnt", "media"}:
        return "/" + "/".join(parts[1:3])
    return path.anchor or "/"


def check_disk(
    paths: tuple[Path, ...],
    min_free_gb: float,
    warn_free_gb: float,
) -> list[CheckResult]:
    volumes: dict[object, tuple[str, Path]] = {}
    for path in paths:
        candidate = path.expanduser()
        try:
            stat = candidate.stat()
        except OSError:
            continue
        if not candidate.is_dir():
            continue
        resolved = candidate.resolve()
        label = _volume_label(resolved)
        if os.name == "nt":
            drive, _ = os.path.splitdrive(str(resolved))
            key: object = ("drive", drive.casefold()) if drive else ("path", str(resolved).casefold())
        else:
            key = stat.st_dev
        if key not in volumes:
            volumes[key] = (label, candidate)

    results: list[CheckResult] = []
    for device, (label, representative) in sorted(volumes.items(), key=lambda item: item[1][0]):
        started = time.monotonic()
        try:
            usage = shutil.disk_usage(representative)
        except OSError as exc:
            results.append(
                CheckResult(
                    id=f"disk.{device}",
                    category="disk",
                    severity="warn",
                    title=label,
                    detail=f"could not read disk usage: {exc}",
                    fix="Check that the path is readable",
                    duration_ms=int((time.monotonic() - started) * 1000),
                )
            )
            continue
        free_gb = usage.free / (1024**3)
        total_gb = usage.total / (1024**3)
        percent = (usage.free / usage.total * 100) if usage.total else 0
        detail = f"{free_gb:.1f} GB free of {total_gb:.1f} GB ({percent:.0f}% free)"
        if free_gb < min_free_gb:
            severity = "fail"
            detail += f"; minimum is {min_free_gb:.1f} GB"
            fix = "Free disk space before continuing"
        elif free_gb < warn_free_gb:
            severity = "warn"
            detail += f"; warning threshold is {warn_free_gb:.1f} GB"
            fix = "Consider freeing disk space"
        else:
            severity = "pass"
            fix = ""
        results.append(
            CheckResult(
                id=f"disk.{device}",
                category="disk",
                severity=severity,
                title=label,
                detail=detail,
                fix=fix,
                duration_ms=int((time.monotonic() - started) * 1000),
            )
        )
    if not results:
        results.append(
            CheckResult(
                id="disk.none",
                category="disk",
                severity="skip",
                title="Disk space",
                detail="no readable directories to check",
            )
        )
    return results
