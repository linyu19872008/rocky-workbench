"""Inspect worktrees, switch target branches, and fast-forward only."""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass

from workbench.repos.config_file import STAY, ConfigError, RepoSpec

GIT_TIMEOUT = 180


@dataclass
class Outcome:
    spec: RepoSpec
    kind: str
    current: str
    target: str
    detail: str  # English human-readable
    detail_code: str = ""
    detail_args: dict | None = None
    will_switch: bool = False
    will_skip: bool = False
    behind: bool = False  # True when local is behind remote


def outcome(
    spec: RepoSpec,
    kind: str,
    current: str,
    target: str,
    detail: str,
    detail_code: str = "",
    detail_args: dict | None = None,
    **kwargs,
) -> Outcome:
    return Outcome(
        spec,
        kind,
        current,
        target,
        detail,
        detail_code=detail_code,
        detail_args=detail_args,
        **kwargs,
    )


def last_line(text: str) -> str:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return lines[-1] if lines else ""


def git(path: str, *args: str, timeout: int = GIT_TIMEOUT) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["LC_ALL"] = "C"
    if os.name == "nt":
        env["GCM_INTERACTIVE"] = "Never"
    command = ["git", "-c", "advice.detachedHead=false", "-c", "core.quotepath=false"]
    if os.name == "nt":
        command.extend(["-c", "core.longpaths=true"])
    command.extend(["-C", path, *args])
    return subprocess.run(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        env=env,
    )


def is_git_repo(path: str) -> bool:
    return os.path.isdir(path) and os.path.exists(os.path.join(path, ".git"))


def current_branch(path: str) -> str:
    result = git(path, "rev-parse", "--abbrev-ref", "HEAD")
    if result.returncode != 0:
        raise RuntimeError(last_line(result.stderr) or "Could not read current branch")
    return result.stdout.strip()


def display_branch(name: str) -> str:
    if name == "HEAD":
        return "detached HEAD"
    return name


def git_dir(path: str) -> str:
    result = git(path, "rev-parse", "--git-dir")
    if result.returncode != 0:
        return ""
    directory = result.stdout.strip()
    if not os.path.isabs(directory):
        directory = os.path.join(path, directory)
    return directory


def worktree_issue(path: str) -> tuple[str | None, int]:
    directory = git_dir(path)
    if directory:
        for code, name in (
            ("rebasing", "rebase-merge"),
            ("rebasing", "rebase-apply"),
            ("merging", "MERGE_HEAD"),
            ("cherry-picking", "CHERRY_PICK_HEAD"),
            ("bisecting", "BISECT_LOG"),
        ):
            if os.path.exists(os.path.join(directory, name)):
                return code, 0
    result = git(path, "status", "--porcelain")
    if result.returncode != 0:
        return last_line(result.stderr) or "Could not read worktree", 0
    lines = [line for line in result.stdout.splitlines() if line.strip()]
    if lines:
        return "dirty", len(lines)
    return None, 0


def skip_detail(issue: str, count: int) -> tuple[str, str, dict | None]:
    if issue == "dirty":
        return (
            f"{count} local change(s), sync will skip",
            "dirty_worktree",
            {"count": count},
        )
    return f"{issue}, sync will skip", issue.replace("-", "_"), None


def local_branch_exists(path: str, branch: str) -> bool:
    result = git(path, "show-ref", "--verify", "--quiet", f"refs/heads/{branch}")
    return result.returncode == 0


def origin_ref_exists(path: str, branch: str) -> bool:
    result = git(path, "rev-parse", "--verify", "--quiet", f"refs/remotes/origin/{branch}")
    return result.returncode == 0


def ahead_behind(path: str, left: str, right: str) -> tuple[int, int] | None:
    result = git(path, "rev-list", "--left-right", "--count", f"{left}...{right}")
    if result.returncode != 0:
        return None
    left_count, right_count = result.stdout.split()
    return int(left_count), int(right_count)


def commit_count(path: str, old: str, new: str) -> int:
    result = git(path, "rev-list", "--count", f"{old}..{new}")
    if result.returncode != 0:
        return 0
    return int(result.stdout.strip() or "0")


def head_sha(path: str) -> str:
    result = git(path, "rev-parse", "HEAD")
    if result.returncode != 0:
        raise RuntimeError(last_line(result.stderr) or "Could not read HEAD")
    return result.stdout.strip()


def resolve_target(spec: RepoSpec, current: str | None) -> str:
    chosen = spec.branch
    if not chosen:
        raise ConfigError(f"{spec.name} has no target branch")
    if chosen != STAY:
        return chosen
    if not current or current == "HEAD":
        raise ValueError("Detached HEAD cannot use stay")
    return current


def fetch_branch(path: str, branch: str) -> tuple[str, str]:
    fetched = git(path, "fetch", "origin", branch)
    if fetched.returncode == 0:
        if origin_ref_exists(path, branch):
            return "ok", ""
        return "error", f"origin/{branch} still missing after fetch"
    probed = git(path, "ls-remote", "--exit-code", "--heads", "origin", f"refs/heads/{branch}")
    if probed.returncode == 2:
        return "missing", ""
    return "error", last_line(fetched.stderr) or last_line(probed.stderr) or "Could not reach remote"


def explain_ff_failure(stderr: str) -> tuple[str, str]:
    text = stderr.lower()
    if "not possible to fast-forward" in text:
        return "Local and remote have diverged; cannot fast-forward", "ff_not_possible"
    if "unrelated histories" in text:
        return "Unrelated histories; cannot fast-forward", "unrelated_histories"
    return last_line(stderr) or "Fast-forward failed", "ff_failed"


def checkout_target(path: str, branch: str) -> tuple[bool, str]:
    if local_branch_exists(path, branch):
        result = git(path, "checkout", branch)
    else:
        result = git(path, "checkout", "--track", f"origin/{branch}")
    if result.returncode != 0:
        return False, last_line(result.stderr) or "Checkout failed"
    return True, ""


def ensure_upstream(path: str, branch: str) -> None:
    current = git(path, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}")
    if current.returncode == 0:
        return
    git(path, "branch", f"--set-upstream-to=origin/{branch}")


def relation_text(ahead: int, behind: int) -> str:
    if ahead == 0 and behind == 0:
        return "in sync"
    if ahead == 0:
        return f"behind {behind}"
    if behind == 0:
        return f"ahead {ahead}"
    return f"diverged: ahead {ahead}, behind {behind}"


def relation_code(ahead: int, behind: int) -> str:
    if ahead == 0 and behind == 0:
        return "in_sync"
    if ahead > 0 and behind > 0:
        return "diverged"
    if behind > 0:
        return "behind"
    return "ahead"


def invalid_repo(spec: RepoSpec, detail: str, detail_code: str = "") -> Outcome:
    codes = {
        "Directory does not exist": "dir_missing",
        "Not a git repository": "not_git",
    }
    code = detail_code or codes.get(detail, "failed")
    return outcome(spec, "failed", "-", "", detail, detail_code=code)


def status_one(spec: RepoSpec, fetch: bool) -> Outcome:
    if not os.path.isdir(spec.path):
        return invalid_repo(spec, "Directory does not exist")
    if not is_git_repo(spec.path):
        return invalid_repo(spec, "Not a git repository")

    try:
        current = current_branch(spec.path)
    except RuntimeError as exc:
        return invalid_repo(spec, str(exc), detail_code="read_branch_failed")

    issue, dirty_count = worktree_issue(spec.path)
    try:
        target = resolve_target(spec, None if current == "HEAD" else current)
    except (ConfigError, ValueError) as exc:
        code = "no_target_branch" if isinstance(exc, ConfigError) else "detached_head_stay"
        return outcome(spec, "failed", display_branch(current), "", str(exc), detail_code=code)

    remote_state = "local"
    remote_error = ""
    if fetch:
        remote_state, remote_error = fetch_branch(spec.path, target)

    bits: list[str] = []
    primary_code = ""
    detail_args: dict | None = None
    behind_flag = False

    if issue:
        skip_text, skip_code, skip_args = skip_detail(issue, dirty_count)
        bits.append(skip_text)
        primary_code = skip_code
        detail_args = skip_args

    if remote_state == "missing":
        bits.append(f"Remote has no branch {target}")
        primary_code = "remote_missing_branch"
        detail_args = {"branch": target}
    elif remote_state == "error":
        bits.append(f"Could not reach remote: {remote_error}")
        primary_code = "remote_fetch_error"

    will_switch = issue is None and current != target
    compared = False
    if remote_state == "ok" or (remote_state == "local" and origin_ref_exists(spec.path, target)):
        if not will_switch and current == target:
            found = ahead_behind(spec.path, "HEAD", f"origin/{target}")
            if found is not None:
                ahead, behind = found
                text = relation_text(ahead, behind)
                if text != "in sync":
                    bits.append(text)
                    primary_code = relation_code(ahead, behind)
                    detail_args = {"ahead": ahead, "behind": behind}
                    behind_flag = behind > 0
                compared = True
        elif local_branch_exists(spec.path, target):
            found = ahead_behind(spec.path, f"refs/heads/{target}", f"origin/{target}")
            if found is not None:
                ahead, behind = found
                if will_switch and ahead == 0 and behind > 0:
                    bits.append(f"Will fast-forward {behind} commit(s) after switch")
                    primary_code = "will_switch_ff"
                    detail_args = {"behind": behind, "branch": target}
                    behind_flag = True
                elif ahead or behind:
                    bits.append(f"Local branch exists; {relation_text(ahead, behind)}")
                    primary_code = relation_code(ahead, behind)
                    detail_args = {"ahead": ahead, "behind": behind}
                    behind_flag = behind > 0
                compared = True
        elif will_switch:
            bits.append("No local branch yet")
            primary_code = "branch_missing_local"
            compared = True

    if will_switch:
        bits.insert(0, f"Will switch from {display_branch(current)} to {target}")
        primary_code = "will_switch"
        detail_args = {"from": display_branch(current), "to": target}
    elif issue and current != target:
        bits.append(f"Currently on {display_branch(current)}")
    elif spec.keeps_current and "keep current" not in " ".join(bits).lower():
        bits.append("Keeping current branch")
        if not primary_code:
            primary_code = "keep_current"
    elif remote_state == "local" and not compared and not issue:
        bits.append("No remote tracking ref locally")
        primary_code = "no_remote_tracking"
    elif not bits:
        bits.append("Up to date")
        primary_code = "up_to_date"

    return outcome(
        spec,
        "failed" if remote_state == "error" else "info",
        display_branch(current),
        target,
        "; ".join(bits),
        detail_code=primary_code,
        detail_args=detail_args,
        will_switch=will_switch,
        will_skip=issue is not None,
        behind=behind_flag,
    )


def sync_one(spec: RepoSpec) -> Outcome:
    if not os.path.isdir(spec.path):
        return invalid_repo(spec, "Directory does not exist")
    if not is_git_repo(spec.path):
        return invalid_repo(spec, "Not a git repository")

    try:
        current = current_branch(spec.path)
    except RuntimeError as exc:
        return invalid_repo(spec, str(exc), detail_code="read_branch_failed")

    issue, dirty_count = worktree_issue(spec.path)
    shown = display_branch(current)
    if issue:
        target = ""
        try:
            target = resolve_target(spec, None if current == "HEAD" else current)
        except (ConfigError, ValueError):
            target = ""
        skip_text, skip_code, skip_args = skip_detail(issue, dirty_count)
        return outcome(
            spec, "skipped", shown, target, skip_text,
            detail_code=skip_code, detail_args=skip_args, will_skip=True,
        )

    try:
        target = resolve_target(spec, None if current == "HEAD" else current)
    except (ConfigError, ValueError) as exc:
        code = "no_target_branch" if isinstance(exc, ConfigError) else "detached_head_stay"
        return outcome(spec, "failed", shown, "", str(exc), detail_code=code)

    remote_state, remote_error = fetch_branch(spec.path, target)
    if remote_state == "missing":
        return outcome(
            spec, "missing", shown, target, f"Remote has no branch {target}",
            detail_code="remote_missing_branch", detail_args={"branch": target},
        )
    if remote_state == "error":
        return outcome(
            spec, "failed", shown, target, remote_error,
            detail_code="remote_fetch_error",
        )

    switched_from = ""
    if current != target:
        if local_branch_exists(spec.path, target):
            found = ahead_behind(spec.path, f"refs/heads/{target}", f"origin/{target}")
            if found is not None and found[0] > 0 and found[1] > 0:
                ahead, behind = found
                return outcome(
                    spec,
                    "failed",
                    shown,
                    target,
                    f"{target} diverged from remote (ahead {ahead}, behind {behind}); not switching",
                    detail_code="diverged_no_switch",
                    detail_args={"ahead": ahead, "behind": behind, "branch": target},
                    behind=True,
                )
        ok, error = checkout_target(spec.path, target)
        if not ok:
            return outcome(spec, "failed", shown, target, error, detail_code="checkout_failed")
        switched_from = shown
        shown = target

    ensure_upstream(spec.path, target)
    before_merge = head_sha(spec.path)
    merged = git(spec.path, "merge", "--ff-only", f"origin/{target}")
    if merged.returncode != 0:
        ff_detail, ff_code = explain_ff_failure(merged.stderr)
        return outcome(spec, "failed", shown, target, ff_detail, detail_code=ff_code)

    after = head_sha(spec.path)
    advanced = commit_count(spec.path, before_merge, after) if before_merge != after else 0
    if switched_from:
        detail = f"Switched from {switched_from} to {target}"
        code = "switched"
        args: dict | None = {"from": switched_from, "to": target}
        if advanced:
            detail += f"; fast-forwarded {advanced} commit(s)"
            code = "switched_ff"
            args["commits"] = advanced
        else:
            found = ahead_behind(spec.path, "HEAD", f"origin/{target}")
            if found is not None and found[0] > 0 and found[1] == 0:
                detail += f"; ahead {found[0]} commit(s) locally"
                code = "switched_ahead"
                args["ahead"] = found[0]
        return outcome(
            spec, "switched", target, target, detail,
            detail_code=code, detail_args=args, will_switch=True,
        )

    if advanced:
        return outcome(
            spec, "updated", target, target, f"Fast-forwarded {advanced} commit(s)",
            detail_code="fast_forward", detail_args={"commits": advanced},
        )

    found = ahead_behind(spec.path, "HEAD", f"origin/{target}")
    if found is not None and found[0] > 0 and found[1] == 0:
        return outcome(
            spec, "uptodate", target, target, f"Ahead {found[0]} commit(s) locally",
            detail_code="ahead", detail_args={"ahead": found[0]},
        )
    return outcome(spec, "uptodate", target, target, "Up to date", detail_code="up_to_date")