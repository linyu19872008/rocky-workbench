"""仓库记录。目标分支写在每条记录上。"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

STAY = "stay"


class ConfigError(Exception):
    pass


@dataclass(frozen=True)
class RepoSpec:
    name: str
    root: str
    branch: str
    enabled: bool
    order: int
    id: int = 0
    directory_id: int = 0

    @property
    def path(self) -> str:
        return os.path.join(self.root, self.name)

    @property
    def keeps_current(self) -> bool:
        return self.branch == STAY

    @property
    def configured_target(self) -> str:
        return self.branch


def project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def default_db_path() -> Path:
    return project_root() / "data" / "workbench.db"


def adopt_legacy_db(db_path: Path, *, root: Path | None = None) -> None:
    """默认清单改到 data/ 后，把根目录里的旧文件移过去。不覆盖已有文件。"""
    root = project_root() if root is None else root
    default = root / "data" / "workbench.db"
    try:
        chosen = db_path.expanduser().resolve()
        target = default.resolve()
    except OSError:
        return
    if chosen != target:
        return
    legacy = root / "workbench.db"
    if default.exists() or not legacy.is_file():
        return
    default.parent.mkdir(parents=True, exist_ok=True)
    for name in ("workbench.db", "workbench.db-wal", "workbench.db-shm"):
        source = root / name
        if source.exists():
            source.rename(default.parent / name)


def check_repo_name(name: str) -> str:
    cleaned = name.strip()
    if (
        not cleaned
        or cleaned in {".", ".."}
        or cleaned.startswith("#")
        or "/" in cleaned
        or "\\" in cleaned
        or ":" in cleaned
        or any(char.isspace() for char in cleaned)
    ):
        raise ConfigError(f"仓库名不合法: {name}")
    return cleaned


def check_branch_name(branch: str) -> str:
    if not isinstance(branch, str):
        raise ConfigError("目标分支不能为空")
    cleaned = branch.strip()
    if not cleaned:
        raise ConfigError("目标分支不能为空")
    if cleaned != STAY and (":" in cleaned or any(char.isspace() for char in cleaned)):
        raise ConfigError("分支名不能包含空格或冒号")
    if cleaned in {".", ".."} or cleaned.startswith("/") or "\\" in cleaned or cleaned.startswith("-"):
        raise ConfigError(f"分支名不合法: {cleaned}")
    return cleaned
