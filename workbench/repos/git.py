"""检查工作区、切换目标分支，并且只做快进。"""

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
    detail: str
    will_switch: bool = False
    will_skip: bool = False


def last_line(text: str) -> str:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return lines[-1] if lines else ""


def git(path: str, *args: str, timeout: int = GIT_TIMEOUT) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["LC_ALL"] = "C"
    return subprocess.run(
        ["git", "-c", "advice.detachedHead=false", "-C", path, *args],
        capture_output=True,
        text=True,
        errors="replace",
        timeout=timeout,
        env=env,
    )


def is_git_repo(path: str) -> bool:
    return os.path.isdir(path) and os.path.exists(os.path.join(path, ".git"))


def current_branch(path: str) -> str:
    result = git(path, "rev-parse", "--abbrev-ref", "HEAD")
    if result.returncode != 0:
        raise RuntimeError(last_line(result.stderr) or "无法读取当前分支")
    return result.stdout.strip()


def display_branch(name: str) -> str:
    if name == "HEAD":
        return "分离头指针"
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
        for label, name in (
            ("正在变基", "rebase-merge"),
            ("正在变基", "rebase-apply"),
            ("正在合并", "MERGE_HEAD"),
            ("正在拣选提交", "CHERRY_PICK_HEAD"),
            ("正在二分", "BISECT_LOG"),
        ):
            if os.path.exists(os.path.join(directory, name)):
                return label, 0
    result = git(path, "status", "--porcelain")
    if result.returncode != 0:
        return last_line(result.stderr) or "无法读取工作区", 0
    lines = [line for line in result.stdout.splitlines() if line.strip()]
    if lines:
        return "dirty", len(lines)
    return None, 0


def skip_detail(issue: str, count: int) -> str:
    if issue == "dirty":
        return f"有 {count} 处本地改动，同步会跳过"
    return f"{issue}，同步会跳过"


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
        raise RuntimeError(last_line(result.stderr) or "无法读取 HEAD")
    return result.stdout.strip()


def resolve_target(spec: RepoSpec, current: str | None) -> str:
    chosen = spec.branch
    if not chosen:
        raise ConfigError(f"{spec.name} 没有目标分支")
    if chosen != STAY:
        return chosen
    if not current or current == "HEAD":
        raise ValueError("当前是分离头指针，不能使用 stay")
    return current


def fetch_branch(path: str, branch: str) -> tuple[str, str]:
    fetched = git(path, "fetch", "origin", branch)
    if fetched.returncode == 0:
        if origin_ref_exists(path, branch):
            return "ok", ""
        return "error", f"fetch 之后仍没有 origin/{branch}"
    probed = git(path, "ls-remote", "--exit-code", "--heads", "origin", f"refs/heads/{branch}")
    if probed.returncode == 2:
        return "missing", ""
    return "error", last_line(fetched.stderr) or last_line(probed.stderr) or "访问远端失败"


def explain_ff_failure(stderr: str) -> str:
    text = stderr.lower()
    if "not possible to fast-forward" in text:
        return "本地提交和远端分叉，不能快进"
    if "unrelated histories" in text:
        return "历史不相干，不能快进"
    return last_line(stderr) or "快进失败"


def checkout_target(path: str, branch: str) -> tuple[bool, str]:
    if local_branch_exists(path, branch):
        result = git(path, "checkout", branch)
    else:
        result = git(path, "checkout", "--track", f"origin/{branch}")
    if result.returncode != 0:
        return False, last_line(result.stderr) or "切换分支失败"
    return True, ""


def ensure_upstream(path: str, branch: str) -> None:
    current = git(path, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}")
    if current.returncode == 0:
        return
    git(path, "branch", f"--set-upstream-to=origin/{branch}")


def relation_text(ahead: int, behind: int) -> str:
    if ahead == 0 and behind == 0:
        return "一致"
    if ahead == 0:
        return f"落后 {behind}"
    if behind == 0:
        return f"领先 {ahead}"
    return f"分叉：领先 {ahead}，落后 {behind}"


def invalid_repo(spec: RepoSpec, detail: str) -> Outcome:
    return Outcome(spec, "failed", "-", "", detail)


def status_one(spec: RepoSpec, fetch: bool) -> Outcome:
    if not os.path.isdir(spec.path):
        return invalid_repo(spec, "目录不存在")
    if not is_git_repo(spec.path):
        return invalid_repo(spec, "不是 git 仓库")

    try:
        current = current_branch(spec.path)
    except RuntimeError as exc:
        return invalid_repo(spec, str(exc))

    issue, dirty_count = worktree_issue(spec.path)
    try:
        target = resolve_target(spec, None if current == "HEAD" else current)
    except (ConfigError, ValueError) as exc:
        return Outcome(spec, "failed", display_branch(current), "", str(exc))

    remote_state = "local"
    remote_error = ""
    if fetch:
        remote_state, remote_error = fetch_branch(spec.path, target)

    bits: list[str] = []
    if issue:
        bits.append(skip_detail(issue, dirty_count))
    if remote_state == "missing":
        bits.append(f"远端没有 {target}")
    elif remote_state == "error":
        bits.append(f"无法访问远端：{remote_error}")

    will_switch = issue is None and current != target
    compared = False
    if remote_state == "ok" or (remote_state == "local" and origin_ref_exists(spec.path, target)):
        if not will_switch and current == target:
            found = ahead_behind(spec.path, "HEAD", f"origin/{target}")
            if found is not None:
                text = relation_text(*found)
                if text != "一致":
                    bits.append(text)
                compared = True
        elif local_branch_exists(spec.path, target):
            found = ahead_behind(spec.path, f"refs/heads/{target}", f"origin/{target}")
            if found is not None:
                ahead, behind = found
                if will_switch and ahead == 0 and behind > 0:
                    bits.append(f"切过去后快进 {behind} 个提交")
                elif ahead or behind:
                    bits.append(f"本地已有该分支，{relation_text(ahead, behind)}")
                compared = True
        elif will_switch:
            bits.append("本地还没有这个分支")
            compared = True

    if will_switch:
        bits.insert(0, f"将从 {display_branch(current)} 切到 {target}")
    elif issue and current != target:
        bits.append(f"当前是 {display_branch(current)}")
    elif spec.keeps_current and "保持当前分支" not in bits:
        bits.append("保持当前分支")
    elif remote_state == "local" and not compared and not issue:
        bits.append("本地没有远端记录")
    elif not bits:
        bits.append("已是最新")

    return Outcome(
        spec,
        "failed" if remote_state == "error" else "info",
        display_branch(current),
        target,
        "；".join(bits),
        will_switch=will_switch,
        will_skip=issue is not None,
    )


def sync_one(spec: RepoSpec) -> Outcome:
    if not os.path.isdir(spec.path):
        return invalid_repo(spec, "目录不存在")
    if not is_git_repo(spec.path):
        return invalid_repo(spec, "不是 git 仓库")

    try:
        current = current_branch(spec.path)
    except RuntimeError as exc:
        return invalid_repo(spec, str(exc))

    issue, dirty_count = worktree_issue(spec.path)
    shown = display_branch(current)
    if issue:
        target = ""
        try:
            target = resolve_target(spec, None if current == "HEAD" else current)
        except (ConfigError, ValueError):
            target = ""
        return Outcome(spec, "skipped", shown, target, skip_detail(issue, dirty_count), will_skip=True)

    try:
        target = resolve_target(spec, None if current == "HEAD" else current)
    except (ConfigError, ValueError) as exc:
        return Outcome(spec, "failed", shown, "", str(exc))

    remote_state, remote_error = fetch_branch(spec.path, target)
    if remote_state == "missing":
        return Outcome(spec, "missing", shown, target, f"远端没有 {target}")
    if remote_state == "error":
        return Outcome(spec, "failed", shown, target, remote_error)

    switched_from = ""
    if current != target:
        if local_branch_exists(spec.path, target):
            found = ahead_behind(spec.path, f"refs/heads/{target}", f"origin/{target}")
            if found is not None and found[0] > 0 and found[1] > 0:
                ahead, behind = found
                return Outcome(
                    spec,
                    "failed",
                    shown,
                    target,
                    f"{target} 和远端分叉（领先 {ahead}，落后 {behind}），没有切换",
                )
        ok, error = checkout_target(spec.path, target)
        if not ok:
            return Outcome(spec, "failed", shown, target, error)
        switched_from = shown
        shown = target

    ensure_upstream(spec.path, target)
    before_merge = head_sha(spec.path)
    merged = git(spec.path, "merge", "--ff-only", f"origin/{target}")
    if merged.returncode != 0:
        return Outcome(spec, "failed", shown, target, explain_ff_failure(merged.stderr))

    after = head_sha(spec.path)
    advanced = commit_count(spec.path, before_merge, after) if before_merge != after else 0
    if switched_from:
        detail = f"从 {switched_from} 切到 {target}"
        if advanced:
            detail += f"，快进 {advanced} 个提交"
        else:
            found = ahead_behind(spec.path, "HEAD", f"origin/{target}")
            if found is not None and found[0] > 0 and found[1] == 0:
                detail += f"，本地领先 {found[0]} 个提交"
        return Outcome(spec, "switched", target, target, detail, will_switch=True)

    if advanced:
        return Outcome(spec, "updated", target, target, f"快进 {advanced} 个提交")

    found = ahead_behind(spec.path, "HEAD", f"origin/{target}")
    if found is not None and found[0] > 0 and found[1] == 0:
        return Outcome(spec, "uptodate", target, target, f"本地领先 {found[0]} 个提交")
    return Outcome(spec, "uptodate", target, target, "已是最新")
