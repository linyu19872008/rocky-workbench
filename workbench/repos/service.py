"""Shared status, sync, and branch changes for CLI and web."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from workbench.repos.config_file import STAY, ConfigError, RepoSpec, check_repo_name
from workbench.repos.git import (
    CancelToken,
    OperationCancelled,
    Outcome,
    current_branch,
    git,
    invalid_repo,
    is_git_repo,
    last_line,
    set_cancel_token,
    status_one,
    sync_one,
)
from workbench.repos.store import (
    add_directory,
    add_repo,
    ensure_ready,
    list_directories,
    list_repos,
    remove_repo as delete_repo,
    set_branch,
    set_enabled,
)

DEFAULT_JOBS = 6

KINDS = (
    ("uptodate", "Up to date"),
    ("updated", "Updated"),
    ("switched", "Switched"),
    ("skipped", "Skipped"),
    ("missing", "Branch missing"),
    ("failed", "Failed"),
)


def select_specs(specs: list[RepoSpec], names: list[str]) -> list[RepoSpec]:
    if not names:
        return list(specs)
    by_repo: dict[str, list[RepoSpec]] = {}
    for spec in specs:
        by_repo.setdefault(spec.name, []).append(spec)
    chosen: list[RepoSpec] = []
    seen: set[int] = set()
    for name in names:
        matched = by_repo.get(name)
        if not matched:
            raise ConfigError(f"Not in catalog: {name}")
        if len(matched) > 1:
            raise ConfigError(f"{name} appears in multiple directories")
        spec = matched[0]
        if spec.id not in seen:
            seen.add(spec.id)
            chosen.append(spec)
    return chosen


def run_all(
    specs: list[RepoSpec],
    jobs: int,
    worker: Callable[[RepoSpec], Outcome],
    on_result: Callable[[Outcome], None] | None = None,
    on_start: Callable[[RepoSpec], None] | None = None,
    cancel: CancelToken | None = None,
) -> list[Outcome]:
    results: list[Outcome] = []

    def run_one(spec: RepoSpec) -> Outcome:
        set_cancel_token(cancel)
        try:
            if on_start is not None:
                on_start(spec)
            return worker(spec)
        finally:
            set_cancel_token(None)

    pool = ThreadPoolExecutor(max_workers=max(1, jobs))
    futures = {pool.submit(run_one, spec): spec for spec in specs}
    try:
        for future in as_completed(futures):
            spec = futures[future]
            try:
                outcome = future.result()
            except subprocess.TimeoutExpired:
                outcome = invalid_repo(spec, "Timed out", detail_code="timeout")
            except OperationCancelled:
                outcome = invalid_repo(spec, "Operation cancelled", detail_code="cancelled")
            except (BrokenPipeError, ConnectionResetError):
                if cancel is not None:
                    cancel.cancel()
                raise
            except Exception as exc:
                outcome = invalid_repo(spec, str(exc), detail_code="failed")
            results.append(outcome)
            if on_result is not None:
                on_result(outcome)
    except BaseException:
        if cancel is not None:
            cancel.cancel()
        for future in futures:
            future.cancel()
        pool.shutdown(wait=False, cancel_futures=True)
        raise
    else:
        pool.shutdown(wait=True)
    return results


def collect_status(
    db_path: Path,
    names: list[str],
    *,
    fetch: bool,
    jobs: int = DEFAULT_JOBS,
    on_result: Callable[[Outcome], None] | None = None,
    on_start: Callable[[RepoSpec], None] | None = None,
    cancel: CancelToken | None = None,
) -> list[Outcome]:
    ensure_ready(db_path)
    specs = select_specs(list_repos(db_path, enabled_only=True), names)
    return run_all(specs, jobs, lambda spec: status_one(spec, fetch=fetch), on_result, on_start, cancel)


def collect_sync(
    db_path: Path,
    names: list[str],
    *,
    jobs: int = DEFAULT_JOBS,
    on_result: Callable[[Outcome], None] | None = None,
    on_start: Callable[[RepoSpec], None] | None = None,
    cancel: CancelToken | None = None,
) -> list[Outcome]:
    ensure_ready(db_path)
    specs = select_specs(list_repos(db_path, enabled_only=True), names)
    return run_all(specs, jobs, sync_one, on_result, on_start, cancel)


def change_branch(db_path: Path, repo_id: int, branch: str) -> RepoSpec:
    return set_branch(db_path, repo_id, branch)


def change_enabled(db_path: Path, repo_id: int, enabled: bool) -> RepoSpec:
    return set_enabled(db_path, repo_id, enabled)


def remove_repo(db_path: Path, repo_id: int) -> None:
    delete_repo(db_path, repo_id)


def create_directory(db_path: Path, path: str):
    return add_directory(db_path, path)


class FolderCancelled(Exception):
    pass


_FOLDER_PICK = threading.Lock()
_FOLDER_PROMPT = "Select the directory that contains your code"


def folder_script(default: str | None = None) -> str:
    script = f'POSIX path of (choose folder with prompt "{_FOLDER_PROMPT}"'
    if default and os.path.isdir(default):
        script += f' default location POSIX file "{_apple_string(default)}"'
    return script + ")"


_WINDOWS_PICKER_SCRIPT = r"""
Add-Type -AssemblyName System.Windows.Forms
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$dialog = New-Object System.Windows.Forms.FolderBrowserDialog
$dialog.Description = 'Select the directory that contains your code'
if ($env:ROCKY_WORKBENCH_PICK_DEFAULT) {
    $dialog.SelectedPath = $env:ROCKY_WORKBENCH_PICK_DEFAULT
}
$result = $dialog.ShowDialog()
if ($result -ne [System.Windows.Forms.DialogResult]::OK) { exit 2 }
[Console]::Out.Write($dialog.SelectedPath)
"""


def _clean_selected_path(path: str) -> str:
    path = path.strip()
    if os.name == "nt":
        if len(path) > 3 and path.endswith("\\"):
            path = path[:-1]
    elif path.endswith("/") and path != "/":
        path = path[:-1]
    return path


def _choose_folder_macos(default: str | None, run: Callable) -> str:
    try:
        result = run(
            ["osascript", "-e", folder_script(default)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    except OSError as exc:
        raise ConfigError(
            "System folder picker is unavailable; type the path instead",
            code="picker_unavailable",
        ) from exc
    if result.returncode != 0:
        error = (result.stderr or "").strip()
        if "User canceled" in error or "-128" in error:
            raise FolderCancelled()
        raise ConfigError(error or "Could not open folder picker", code="picker_failed")
    path = _clean_selected_path(result.stdout or "")
    if not path:
        raise ConfigError("No directory selected", code="picker_failed")
    return path


def _choose_folder_windows(default: str | None, run: Callable) -> str:
    executable = shutil.which("powershell") or shutil.which("pwsh")
    if not executable:
        raise ConfigError(
            "System folder picker is unavailable; type the path instead",
            code="picker_unavailable",
        )
    env = os.environ.copy()
    if default and os.path.isdir(default):
        env["ROCKY_WORKBENCH_PICK_DEFAULT"] = default
    try:
        result = run(
            [executable, "-NoProfile", "-STA", "-Command", _WINDOWS_PICKER_SCRIPT],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
            env=env,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ConfigError(
            "System folder picker is unavailable; type the path instead",
            code="picker_unavailable",
        ) from exc
    if result.returncode == 2:
        raise FolderCancelled()
    if result.returncode != 0:
        error = (result.stderr or "").strip()
        raise ConfigError(error or "Could not open folder picker", code="picker_failed")
    path = _clean_selected_path(result.stdout or "")
    if not path:
        raise ConfigError("No directory selected", code="picker_failed")
    return path


def choose_folder(default: str | None = None, runner: Callable | None = None) -> str:
    run = runner or subprocess.run
    if sys.platform == "darwin":
        return _choose_folder_macos(default, run)
    if os.name == "nt":
        return _choose_folder_windows(default, run)
    raise ConfigError(
        "System folder picker is unavailable; type the path instead",
        code="picker_unavailable",
    )


def pick_directory(db_path: Path, chooser: Callable[[str | None], str] | None = None):
    """Open a system folder picker. On cancel, return None without writing the catalog."""
    if not _FOLDER_PICK.acquire(blocking=False):
        raise ConfigError("Folder picker already open")
    choose = chooser or choose_folder
    try:
        directories = list_directories(db_path)
        default = directories[-1].path if directories else None
        try:
            chosen = choose(default)
        except FolderCancelled:
            return None
    finally:
        _FOLDER_PICK.release()
    return add_directory(db_path, chosen)


def _apple_string(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')


def create_repo(db_path: Path, directory_id: int, name: str, branch: str, enabled: bool) -> RepoSpec:
    return add_repo(db_path, directory_id, name, branch, enabled)


def outcome_payload(outcome: Outcome) -> dict:
    detail = outcome.detail
    switching = outcome.will_switch and outcome.kind in {"info", "failed"}
    payload = spec_payload(outcome.spec)
    payload.update(
        {
            "current": outcome.current,
            "target": "keep current" if outcome.spec.keeps_current else outcome.target,
            "detail": detail,
            "detail_code": outcome.detail_code,
            "detail_args": outcome.detail_args,
            "kind": outcome.kind,
            "switching": switching,
            "dirty": outcome.will_skip,
            "behind": outcome.behind,
            "failed": outcome.kind in {"failed", "missing"},
        }
    )
    return payload


def maintenance_payload(db_path: Path) -> dict:
    ensure_ready(db_path)
    directories = list_directories(db_path)
    specs = list_repos(db_path)
    return {
        "directories": [{"id": item.id, "path": item.path} for item in directories],
        "paused": [spec_payload(spec) for spec in specs if not spec.enabled],
        "repos": [spec_payload(spec) for spec in specs if spec.enabled],
    }


def spec_payload(spec: RepoSpec) -> dict:
    return {
        "id": spec.id,
        "name": spec.name,
        "directoryId": spec.directory_id,
        "directory": spec.root,
        "order": spec.order,
        "branch": spec.branch,
        "current": "",
        "target": "keep current" if spec.keeps_current else spec.branch,
        "detail": "Not checked yet",
        "detail_code": "unchecked",
        "detail_args": None,
        "kind": "pending",
        "switching": False,
        "dirty": False,
        "behind": False,
        "failed": False,
    }


def available_repos(db_path: Path, directory_id: int) -> dict:
    """Git repos under this directory that are not yet in the catalog."""
    ensure_ready(db_path)
    directories = {item.id: item for item in list_directories(db_path)}
    directory = directories.get(directory_id)
    if directory is None:
        raise ConfigError("Directory not found")
    taken = {spec.name for spec in list_repos(db_path) if spec.directory_id == directory_id}
    repos = []
    if os.path.isdir(directory.path):
        for name in sorted(os.listdir(directory.path), key=str.lower):
            if name.startswith(".") or name in taken:
                continue
            if not is_git_repo(os.path.join(directory.path, name)):
                continue
            repos.append({"name": name})
    return {"directoryId": directory_id, "repos": repos}


def branch_choices(db_path: Path, directory_id: int, repo: str) -> dict:
    """Local and cached origin branches; does not fetch remote."""
    name = check_repo_name(repo)
    ensure_ready(db_path)
    directories = {item.id: item for item in list_directories(db_path)}
    directory = directories.get(directory_id)
    if directory is None:
        raise ConfigError("Directory not found")
    path = os.path.join(directory.path, name)
    if not is_git_repo(path):
        raise ConfigError(f"Repository not found: {name}")
    result = git(path, "for-each-ref", "--format=%(refname:short)", "refs/heads", "refs/remotes/origin")
    if result.returncode != 0:
        raise ConfigError(last_line(result.stderr) or "Could not list branches")
    branches: list[str] = []
    seen: set[str] = set()
    for line in result.stdout.splitlines():
        branch = line.strip()
        if not branch or branch == "origin" or branch.endswith("/HEAD"):
            continue
        if branch.startswith("origin/"):
            branch = branch[len("origin/") :]
        if not branch or branch in seen or branch == STAY:
            continue
        seen.add(branch)
        branches.append(branch)
    branches.sort(key=str.lower)
    try:
        current = current_branch(path)
    except RuntimeError:
        current = ""
    return {"name": name, "current": current, "branches": branches}


def summary_payload(results: list[Outcome]) -> dict:
    counts = {kind: 0 for kind, _label in KINDS}
    for outcome in results:
        if outcome.kind in counts:
            counts[outcome.kind] += 1
    return {
        "total": len(results),
        "switching": sum(1 for outcome in results if outcome.will_switch and outcome.kind == "info"),
        "skipped": sum(1 for outcome in results if outcome.will_skip),
        "failed": sum(1 for outcome in results if outcome.kind in {"failed", "missing"}),
        "kinds": counts,
    }


class OperationLock:
    """Allow only one status or sync run at a time to avoid overlapping git on the same repo."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._current: CancelToken | None = None
        self._state = threading.Lock()

    def acquire(self) -> bool:
        return self._lock.acquire(blocking=False)

    def set_current(self, token: CancelToken) -> None:
        with self._state:
            self._current = token

    def clear_current(self, token: CancelToken) -> None:
        with self._state:
            if self._current is token:
                self._current = None

    def cancel_current(self) -> bool:
        with self._state:
            token = self._current
        if token is None:
            return False
        token.cancel()
        return True

    def release(self) -> None:
        self._lock.release()
