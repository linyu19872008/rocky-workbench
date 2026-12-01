"""Doctor runner: load catalog + manifest, execute checks, return a report."""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from workbench.doctor.checks.certs import check_certificates
from workbench.doctor.checks.dirs import check_directories
from workbench.doctor.checks.disk import check_disk
from workbench.doctor.checks.env import check_env
from workbench.doctor.checks.network import check_network
from workbench.doctor.checks.ports import check_ports
from workbench.doctor.checks.repos import check_repos
from workbench.doctor.checks.tools import check_tools
from workbench.doctor.manifest import (
    DirectoryConfig,
    Manifest,
    detected_tools,
    load_manifest,
)
from workbench.doctor.models import CheckResult, Report
from workbench.repos.service import DEFAULT_JOBS
from workbench.repos.store import list_directories_readonly, list_repos_readonly

TOTAL_SECONDS = 60.0


def run_doctor(
    db_path: Path,
    *,
    network: bool = False,
    manifest_path: Path | None = None,
    jobs: int = DEFAULT_JOBS,
) -> Report:
    started = time.monotonic()
    deadline = started + TOTAL_SECONDS
    manifest = load_manifest(manifest_path)
    report = Report(manifest_path=str(manifest.path), network=network)
    report.checks.extend(_manifest_checks(manifest))

    directories = []
    specs = []
    if not Path(db_path).is_file():
        report.checks.append(
            CheckResult(
                id="catalog",
                category="workspace",
                severity="warn",
                title="Catalog",
                detail=f"database not found: {db_path}",
                fix="Open the workbench once to create the catalog, or pass --db",
            )
        )
    else:
        try:
            directories = list_directories_readonly(db_path)
            specs = list_repos_readonly(db_path)
        except Exception as exc:
            report.checks.append(
                CheckResult(
                    id="catalog",
                    category="workspace",
                    severity="fail",
                    title="Catalog",
                    detail=f"could not read catalog: {exc}",
                    fix="Check the --db path and file permissions",
                )
            )

    if not directories:
        report.checks.append(
            CheckResult(
                id="catalog.empty",
                category="workspace",
                severity="skip",
                title="Catalog",
                detail="no directories in the catalog",
                fix="Add a directory from the web UI",
            )
        )

    configured, unknown = _configured_directories(manifest.directories, directories)
    if unknown:
        report.checks.append(
            CheckResult(
                id="manifest.directory",
                category="config",
                severity="warn",
                title="Manifest directories",
                detail="not in catalog: " + ", ".join(str(path) for path in unknown),
                fix="Remove or correct the [[directory]] path",
            )
        )

    detected = _detected_tools(directories, configured)
    disk_paths = [Path(directory.path) for directory in directories]
    disk_paths.extend([Path(db_path).parent, manifest.path.parent])
    tasks = [
        ("tools", lambda: check_tools(manifest.required_tools, detected, deadline)),
        ("environment", lambda: check_env(tuple(configured))),
        ("disk", lambda: check_disk(tuple(disk_paths), manifest.min_free_gb, manifest.warn_free_gb)),
        ("ports", lambda: check_ports(tuple(configured), deadline)),
        ("certificates", lambda: check_certificates(tuple(configured), deadline)),
    ]
    if directories:
        tasks.append(("workspace", lambda: check_directories(directories)))
        tasks.append(("workspace-repos", lambda: check_repos(db_path, jobs)))
    tasks.append(("network", lambda: check_network(specs, deadline, network)))

    with ThreadPoolExecutor(max_workers=max(1, min(jobs, len(tasks)))) as pool:
        futures = {pool.submit(task): name for name, task in tasks}
        for future in as_completed(futures):
            name = futures[future]
            try:
                report.checks.extend(future.result())
            except Exception as exc:
                report.checks.append(
                    CheckResult(
                        id=f"runner.{name}",
                        category="config" if name == "tools" else "workspace",
                        severity="fail",
                        title=f"{name} checks",
                        detail=f"check group crashed: {exc}",
                        fix="Run the check manually and report the error",
                    )
                )

    report.duration_ms = int((time.monotonic() - started) * 1000)
    return report


def _manifest_checks(manifest: Manifest) -> list[CheckResult]:
    if not manifest.exists:
        return [
            CheckResult(
                id="manifest",
                category="config",
                severity="warn",
                title="Manifest",
                detail=f"not found: {manifest.path}; using auto-detect",
                fix="Create data/rocky-workbench.toml to require tools, env, ports, and certificates",
            )
        ]
    if not manifest.issues:
        return [
            CheckResult(
                id="manifest",
                category="config",
                severity="pass",
                title="Manifest",
                detail=str(manifest.path),
            )
        ]
    severity = "fail" if any(issue.severity == "fail" for issue in manifest.issues) else "warn"
    return [
        CheckResult(
            id="manifest",
            category="config",
            severity=severity,
            title="Manifest",
            detail="; ".join(issue.message for issue in manifest.issues),
            fix="Fix data/rocky-workbench.toml",
        )
    ]


def _configured_directories(
    configs: tuple[DirectoryConfig, ...], directories
) -> tuple[list[tuple[DirectoryConfig, int]], list[Path]]:
    by_path = {Path(directory.path).resolve(): directory.id for directory in directories}
    configured: list[tuple[DirectoryConfig, int]] = []
    unknown: list[Path] = []
    for config in configs:
        matched = by_path.get(config.path)
        if matched is None:
            unknown.append(config.path)
        else:
            configured.append((config, matched))
    return configured, unknown


def _detected_tools(directories, configured: list[tuple[DirectoryConfig, int]]) -> tuple[str, ...]:
    configured_paths = {config.path for config, _ in configured}
    found: set[str] = set()
    for directory in directories:
        path = Path(directory.path).resolve()
        if path not in configured_paths:
            found.update(detected_tools(path))
    return tuple(sorted(found))

