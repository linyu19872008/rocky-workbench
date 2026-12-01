"""Read-only repository status checks, reusing the sync outcome semantics."""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from workbench.doctor.models import CheckResult
from workbench.repos.git import Outcome, status_one
from workbench.repos.service import DEFAULT_JOBS
from workbench.repos.store import list_repos_readonly

MISSING_CODES = {"remote_missing_branch", "no_target_branch", "detached_head_stay", "branch_missing"}


def _severity(outcome: Outcome) -> str:
    if outcome.kind == "failed" or outcome.detail_code in MISSING_CODES:
        return "fail"
    if outcome.will_skip or outcome.behind or outcome.will_switch:
        return "warn"
    return "pass"


def _fix(outcome: Outcome) -> str:
    code = outcome.detail_code
    if outcome.will_skip:
        return "Commit or stash local changes before syncing"
    if code in {"remote_missing_branch", "branch_missing"}:
        return "Check the target branch name, or fetch origin"
    if code == "no_target_branch":
        return "Set a target branch or choose keep current"
    if code == "detached_head_stay":
        return "Check out a branch, or switch the target to keep current"
    if outcome.will_switch:
        return "Run `workbench sync` when you are ready to switch"
    if outcome.behind:
        return "Run `workbench sync` to fast-forward"
    if outcome.kind == "failed":
        return "Fix the repository path or remote configuration"
    return ""


def _title(outcome: Outcome) -> str:
    return outcome.spec.name


def check_repos(db_path: Path, jobs: int = DEFAULT_JOBS) -> list[CheckResult]:
    started = time.monotonic()
    try:
        specs = list_repos_readonly(db_path)
    except Exception as exc:
        return [
            CheckResult(
                id="repo.catalog",
                category="workspace",
                severity="fail",
                title="Repository catalog",
                detail=f"could not read catalog: {exc}",
                fix="Check the --db path or re-open the workbench",
                duration_ms=int((time.monotonic() - started) * 1000),
            )
        ]
    if not specs:
        return [
            CheckResult(
                id="repo.catalog",
                category="workspace",
                severity="skip",
                title="Repositories",
                detail="catalog has no enabled repositories",
                duration_ms=int((time.monotonic() - started) * 1000),
            )
        ]

    results: list[CheckResult] = []
    with ThreadPoolExecutor(max_workers=max(1, min(jobs, len(specs)))) as pool:
        futures = {pool.submit(status_one, spec, False): spec for spec in specs}
        for future in as_completed(futures):
            spec = futures[future]
            item_started = time.monotonic()
            try:
                outcome = future.result()
            except Exception as exc:
                results.append(
                    CheckResult(
                        id=f"repo.{spec.directory_id}.{spec.name}",
                        category="workspace",
                        severity="fail",
                        title=spec.name,
                        detail=f"status check failed: {exc}",
                        fix="Check the repository path and git state",
                        duration_ms=int((time.monotonic() - item_started) * 1000),
                    )
                )
                continue
            detail = outcome.detail or f"{outcome.current} -> {outcome.target}"
            results.append(
                CheckResult(
                    id=f"repo.{spec.directory_id}.{spec.name}",
                    category="workspace",
                    severity=_severity(outcome),
                    title=_title(outcome),
                    detail=detail,
                    fix=_fix(outcome),
                    duration_ms=int((time.monotonic() - item_started) * 1000),
                )
            )
    return sorted(results, key=lambda item: item.id)
