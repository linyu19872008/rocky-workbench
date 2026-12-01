"""Toolchain presence and minimum-version checks."""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass

from workbench.doctor.checks.common import timeout_for
from workbench.doctor.manifest import ToolRequirement
from workbench.doctor.models import CheckResult

VERSION_RE = re.compile(r"(\d+)\.(\d+)(?:\.(\d+))?")
ALIASES = {"python": ("python3", "python", "py")}
DISPLAY = {
    "python": "Python",
    "git": "git",
    "node": "Node.js",
    "pnpm": "pnpm",
    "docker": "Docker",
    "gh": "GitHub CLI",
}
FIXES = {
    "python": "Install Python 3.11+ and put it on PATH",
    "git": "Install git and put it on PATH",
    "node": "Install Node.js and put it on PATH",
    "pnpm": "Enable pnpm (for example: corepack enable pnpm)",
    "docker": "Install Docker and put it on PATH",
    "gh": "Install the GitHub CLI and run gh auth login",
}


@dataclass(frozen=True)
class ToolStatus:
    name: str
    path: str
    version: tuple[int, ...] | None


def _find_executable(name: str) -> tuple[str, str] | None:
    if name == "python" and sys.executable:
        return "python", sys.executable
    for candidate in ALIASES.get(name, (name,)):
        found = shutil.which(candidate)
        if found:
            return candidate, found
    return None


def _read_version(executable: str, deadline: float) -> tuple[int, ...] | None:
    try:
        result = subprocess.run(
            [executable, "--version"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
            timeout=timeout_for(deadline, 5),
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    match = VERSION_RE.search(f"{result.stdout}\n{result.stderr}")
    if match is None:
        return None
    parts = [int(part) for part in match.groups(default="0")]
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts)


def probe_tool(name: str, deadline: float) -> ToolStatus | None:
    found = _find_executable(name)
    if found is None:
        return None
    executable, path = found
    return ToolStatus(name, path, _read_version(executable, deadline))


def check_tools(
    requirements: tuple[ToolRequirement, ...],
    detected: tuple[str, ...],
    deadline: float,
) -> list[CheckResult]:
    results: list[CheckResult] = []
    seen = {requirement.name for requirement in requirements}
    for requirement in requirements:
        started = time.monotonic()
        status = probe_tool(requirement.name, deadline)
        label = DISPLAY.get(requirement.name, requirement.name)
        if status is None:
            results.append(
                CheckResult(
                    id=f"tool.{requirement.name}",
                    category="tools",
                    severity="fail",
                    title=label,
                    detail="not found on PATH",
                    fix=FIXES.get(requirement.name, f"Install {requirement.name} and put it on PATH"),
                    duration_ms=int((time.monotonic() - started) * 1000),
                )
            )
            continue
        if requirement.minimum is not None:
            minimum = requirement.minimum + (0,) * (3 - len(requirement.minimum))
            if status.version is None:
                results.append(
                    CheckResult(
                        id=f"tool.{requirement.name}",
                        category="tools",
                        severity="fail",
                        title=label,
                        detail="installed, but version could not be determined",
                        fix=f"Check `{requirement.name} --version` manually",
                        duration_ms=int((time.monotonic() - started) * 1000),
                    )
                )
                continue
            if status.version < minimum:
                results.append(
                    CheckResult(
                        id=f"tool.{requirement.name}",
                        category="tools",
                        severity="fail",
                        title=label,
                        detail=f"found {'.'.join(map(str, status.version))}, need >= {'.'.join(map(str, minimum))}",
                        fix=FIXES.get(requirement.name, f"Upgrade {requirement.name}"),
                        duration_ms=int((time.monotonic() - started) * 1000),
                    )
                )
                continue
        detail = status.path
        if status.version:
            detail = f"{'.'.join(map(str, status.version))} at {status.path}"
        results.append(
            CheckResult(
                id=f"tool.{requirement.name}",
                category="tools",
                severity="pass",
                title=label,
                detail=detail,
                duration_ms=int((time.monotonic() - started) * 1000),
            )
        )

    for name in detected:
        if name in seen:
            continue
        started = time.monotonic()
        status = probe_tool(name, deadline)
        label = DISPLAY.get(name, name)
        if status is None:
            results.append(
                CheckResult(
                    id=f"tool.{name}",
                    category="tools",
                    severity="warn",
                    title=label,
                    detail="auto-detected in a directory but not found on PATH",
                    fix=FIXES.get(name, f"Install {name} and put it on PATH"),
                    duration_ms=int((time.monotonic() - started) * 1000),
                )
            )
        else:
            results.append(
                CheckResult(
                    id=f"tool.{name}",
                    category="tools",
                    severity="pass",
                    title=label,
                    detail=f"auto-detected; {status.path}",
                    duration_ms=int((time.monotonic() - started) * 1000),
                )
            )
    if not results:
        results.append(
            CheckResult(
                id="tool.none",
                category="tools",
                severity="skip",
                title="Toolchain",
                detail="no required tools and no auto-detected toolchains",
            )
        )
    return results
