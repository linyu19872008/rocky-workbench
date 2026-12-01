"""Read-only remote reachability and gh authentication checks."""

from __future__ import annotations

import shutil
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from workbench.doctor.checks.common import timeout_for
from workbench.doctor.models import CheckResult
from workbench.repos.config_file import RepoSpec
from workbench.repos.git import git
from workbench.repos.service import DEFAULT_JOBS


def check_network(specs: list[RepoSpec], deadline: float, network: bool) -> list[CheckResult]:
    if not network:
        return [
            CheckResult(
                id="network",
                category="network",
                severity="skip",
                title="Network checks",
                detail="disabled; pass --network or set doctor.network = true",
            )
        ]
    results: list[CheckResult] = []
    targets = [spec for spec in specs if not spec.keeps_current]
    with ThreadPoolExecutor(max_workers=max(1, min(DEFAULT_JOBS, len(targets) or 1))) as pool:
        futures = {pool.submit(_remote_check, spec, deadline): spec for spec in targets}
        for future in as_completed(futures):
            results.append(future.result())
    gh = shutil.which("gh")
    if gh is None:
        results.append(
            CheckResult(
                id="gh.auth",
                category="network",
                severity="skip",
                title="GitHub CLI",
                detail="gh is not installed",
                fix="Install the GitHub CLI to check authentication",
            )
        )
    else:
        started = time.monotonic()
        try:
            result = subprocess.run(
                [gh, "auth", "status"],
                capture_output=True,
                text=True,
                errors="replace",
                check=False,
                timeout=timeout_for(deadline, 5),
            )
            severity = "pass" if result.returncode == 0 else "fail"
            detail = "authenticated" if result.returncode == 0 else "not authenticated"
        except (OSError, subprocess.TimeoutExpired) as exc:
            severity = "warn"
            detail = f"could not run gh auth status: {exc}"
        results.append(
            CheckResult(
                id="gh.auth",
                category="network",
                severity=severity,
                title="GitHub CLI",
                detail=detail,
                fix="Run `gh auth login`" if severity != "pass" else "",
                duration_ms=int((time.monotonic() - started) * 1000),
            )
        )
    if not results:
        results.append(
            CheckResult(
                id="network.none",
                category="network",
                severity="skip",
                title="Network checks",
                detail="no repositories with a target branch",
            )
        )
    return results


def _remote_check(spec: RepoSpec, deadline: float) -> CheckResult:
    started = time.monotonic()
    try:
        result = git(
            spec.path,
            "ls-remote",
            "--exit-code",
            "origin",
            spec.branch,
            timeout=int(max(1, timeout_for(deadline, 5))),
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return CheckResult(
            id=f"repo.{spec.directory_id}.{spec.name}.remote",
            category="network",
            severity="warn",
            title=f"{spec.name} remote",
            detail=f"could not check remote: {exc}",
            fix="Check the network connection",
            duration_ms=int((time.monotonic() - started) * 1000),
        )
    if result.returncode == 0:
        return CheckResult(
            id=f"repo.{spec.directory_id}.{spec.name}.remote",
            category="network",
            severity="pass",
            title=f"{spec.name} remote",
            detail=f"origin has {spec.branch}",
            duration_ms=int((time.monotonic() - started) * 1000),
        )
    error = (result.stderr or result.stdout).strip().lower()
    auth = any(token in error for token in ("permission denied", "authentication", "could not read username"))
    return CheckResult(
        id=f"repo.{spec.directory_id}.{spec.name}.remote",
        category="network",
        severity="fail" if auth else "warn",
        title=f"{spec.name} remote",
        detail=f"origin/{spec.branch} is not reachable: {error or 'unknown error'}",
        fix="Check git credentials/SSH keys" if auth else "Check the network connection and remote name",
        duration_ms=int((time.monotonic() - started) * 1000),
    )
