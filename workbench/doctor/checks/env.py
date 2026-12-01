"""Environment-variable presence checks. Values are never read into results."""

from __future__ import annotations

import os
import time

from workbench.doctor.manifest import DirectoryConfig
from workbench.doctor.models import CheckResult


def check_env(configs: tuple[tuple[DirectoryConfig, int], ...]) -> list[CheckResult]:
    results: list[CheckResult] = []
    for config, directory_id in configs:
        required = set(config.required_env)
        optional = set(config.optional_env)
        for key in sorted(required | optional):
            started = time.monotonic()
            present = key in os.environ
            severity = "pass"
            detail = "set"
            fix = ""
            if not present:
                severity = "fail" if key in required else "warn"
                detail = "missing"
                fix = f"Set {key} in the environment that launches workbench"
            results.append(
                CheckResult(
                    id=f"env.{directory_id}.{key}",
                    category="environment",
                    severity=severity,
                    title=key,
                    detail=detail,
                    fix=fix,
                    duration_ms=int((time.monotonic() - started) * 1000),
                )
            )
    if not results:
        results.append(
            CheckResult(
                id="env.none",
                category="environment",
                severity="skip",
                title="Environment variables",
                detail="no required_env/optional_env configured",
            )
        )
    return results
