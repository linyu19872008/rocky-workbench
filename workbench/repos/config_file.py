"""Repository records. Target branch is stored on each row."""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path

STAY = "stay"
APP_DIR = "rocky-workbench"
DB_ENV = "ROCKY_WORKBENCH_DB"


class ConfigError(Exception):
    """User-facing configuration error with an optional stable code."""

    def __init__(self, message: str = "", code: str = "") -> None:
        super().__init__(message)
        self.code = code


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


def source_checkout() -> Path | None:
    """Return the checkout root when running from a source tree, otherwise None."""
    root = project_root()
    if (root / "pyproject.toml").is_file() and (root / "workbench").is_dir():
        return root
    return None


def user_data_dir() -> Path:
    if sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    elif os.name == "nt":
        base = Path(os.environ.get("APPDATA", str(Path.home())))
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", str(Path.home() / ".local" / "share")))
    return base / APP_DIR


def default_db_path() -> Path:
    override = os.environ.get(DB_ENV)
    if override:
        return Path(override).expanduser()
    checkout = source_checkout()
    if checkout is not None:
        return checkout / "data" / "workbench.db"
    return user_data_dir() / "workbench.db"


def adopt_legacy_db(db_path: Path, *, root: Path | None = None) -> None:
    """Move a catalog from the pre-data/ layout into the default location without overwriting."""
    if root is None:
        default = default_db_path()
        legacy_root = project_root()
    else:
        default = root / "data" / "workbench.db"
        legacy_root = root
    try:
        chosen = db_path.expanduser().resolve()
        target = default.resolve()
    except OSError:
        return
    if chosen != target:
        return
    legacy = legacy_root / "workbench.db"
    if default.exists() or not legacy.is_file():
        return
    default.parent.mkdir(parents=True, exist_ok=True)
    for name in ("workbench.db", "workbench.db-wal", "workbench.db-shm"):
        source = legacy_root / name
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