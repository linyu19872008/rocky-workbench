"""Repository records. Target branch is stored on each row."""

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
    """After default catalog moved to data/, relocate the old root-level file without overwriting."""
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
        raise ConfigError(f"Invalid repository name: {name}")
    return cleaned


def check_branch_name(branch: str) -> str:
    if not isinstance(branch, str):
        raise ConfigError("Target branch cannot be empty")
    cleaned = branch.strip()
    if not cleaned:
        raise ConfigError("Target branch cannot be empty")
    if cleaned != STAY and (":" in cleaned or any(char.isspace() for char in cleaned)):
        raise ConfigError("Branch name cannot contain spaces or colons")
    if cleaned in {".", ".."} or cleaned.startswith("/") or "\\" in cleaned or cleaned.startswith("-"):
        raise ConfigError(f"Invalid branch name: {cleaned}")
    return cleaned