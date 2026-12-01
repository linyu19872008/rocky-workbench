"""Catalog stored in local SQLite."""

from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from workbench.repos.config_file import ConfigError, RepoSpec, check_branch_name, check_repo_name
from workbench.repos.migrate import apply_migrations


@dataclass(frozen=True)
class Directory:
    id: int
    path: str


def ensure_ready(db_path: Path) -> None:
    with _session(db_path):
        return


def list_directories(db_path: Path) -> list[Directory]:
    with _session(db_path) as conn:
        rows = conn.execute("SELECT id, path FROM directories ORDER BY id").fetchall()
    return [Directory(row["id"], row["path"]) for row in rows]


def list_repos(db_path: Path, *, enabled_only: bool = False) -> list[RepoSpec]:
    query = """
        SELECT repos.id, repos.name, repos.branch, repos.enabled, repos.position,
               repos.directory_id, directories.path
        FROM repos
        JOIN directories ON directories.id = repos.directory_id
    """
    if enabled_only:
        query += " WHERE repos.enabled = 1"
    query += " ORDER BY repos.position, repos.id"
    with _session(db_path) as conn:
        rows = conn.execute(query).fetchall()
    return [_spec(row) for row in rows]


def _readonly_connection(db_path: Path) -> sqlite3.Connection:
    if not db_path.is_file():
        raise FileNotFoundError(db_path)
    conn = sqlite3.connect(db_path.resolve().as_uri() + "?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def list_directories_readonly(db_path: Path) -> list[Directory]:
    conn = _readonly_connection(db_path)
    try:
        rows = conn.execute("SELECT id, path FROM directories ORDER BY id").fetchall()
    finally:
        conn.close()
    return [Directory(row["id"], row["path"]) for row in rows]


def list_repos_readonly(db_path: Path) -> list[RepoSpec]:
    conn = _readonly_connection(db_path)
    try:
        rows = conn.execute(
            """
            SELECT repos.id, repos.name, repos.branch, repos.enabled, repos.position,
                   repos.directory_id, directories.path
            FROM repos
            JOIN directories ON directories.id = repos.directory_id
            WHERE repos.enabled = 1
            ORDER BY repos.position, repos.id
            """
        ).fetchall()
    finally:
        conn.close()
    return [_spec(row) for row in rows]


def add_directory(db_path: Path, path: str) -> Directory:
    resolved = _existing_dir(path)
    key = _path_key(resolved)
    with _session(db_path) as conn:
        row = next(
            (
                candidate
                for candidate in conn.execute("SELECT id, path FROM directories ORDER BY id").fetchall()
                if _path_key(candidate["path"]) == key
            ),
            None,
        )
        if row is None:
            cursor = conn.execute("INSERT INTO directories (path) VALUES (?)", (resolved,))
            directory_id = int(cursor.lastrowid)
        else:
            directory_id = row["id"]
            resolved = row["path"]
    return Directory(directory_id, resolved)


def add_repo(db_path: Path, directory_id: int, name: str, branch: str, enabled: bool) -> RepoSpec:
    name = check_repo_name(name)
    branch = check_branch_name(branch)
    with _session(db_path) as conn:
        directory = conn.execute("SELECT id, path FROM directories WHERE id = ?", (directory_id,)).fetchone()
        if directory is None:
            raise ConfigError("Directory not found")
        taken = next(
            (
                candidate
                for candidate in conn.execute(
                    "SELECT id, name FROM repos WHERE directory_id = ?",
                    (directory_id,),
                ).fetchall()
                if _path_key(candidate["name"]) == _path_key(name)
            ),
            None,
        )
        if taken is not None:
            raise ConfigError(f"{name} is already in the catalog")
        repo_path = os.path.join(directory["path"], name)
        if not os.path.isdir(repo_path):
            raise ConfigError(f"No directory named {name}")
        if not os.path.exists(os.path.join(repo_path, ".git")):
            raise ConfigError(f"{name} is not a git repository")
        position = conn.execute("SELECT COALESCE(MAX(position), -1) + 1 AS next FROM repos").fetchone()["next"]
        cursor = conn.execute(
            """
            INSERT INTO repos (directory_id, name, branch, enabled, position)
            VALUES (?, ?, ?, ?, ?)
            """,
            (directory_id, name, branch, 1 if enabled else 0, position),
        )
        repo_id = int(cursor.lastrowid)
    return _spec_from(repo_id, name, directory["path"], branch, enabled, position, directory_id)


def set_branch(db_path: Path, repo_id: int, branch: str) -> RepoSpec:
    branch = check_branch_name(branch)
    with _session(db_path) as conn:
        found = conn.execute("SELECT id FROM repos WHERE id = ?", (repo_id,)).fetchone()
        if found is None:
            raise ConfigError("Repository not found in catalog")
        conn.execute("UPDATE repos SET branch = ? WHERE id = ?", (branch, repo_id))
        return _load(conn, repo_id)


def set_enabled(db_path: Path, repo_id: int, enabled: bool) -> RepoSpec:
    with _session(db_path) as conn:
        found = conn.execute("SELECT id FROM repos WHERE id = ?", (repo_id,)).fetchone()
        if found is None:
            raise ConfigError("Repository not found in catalog")
        conn.execute("UPDATE repos SET enabled = ? WHERE id = ?", (1 if enabled else 0, repo_id))
        return _load(conn, repo_id)


def remove_repo(db_path: Path, repo_id: int) -> None:
    """Remove a paused catalog entry. Does not delete files on disk or the parent directory."""
    with _session(db_path) as conn:
        found = conn.execute("SELECT id, enabled FROM repos WHERE id = ?", (repo_id,)).fetchone()
        if found is None:
            raise ConfigError("Repository not found in catalog")
        if found["enabled"]:
            raise ConfigError("Disable the repo before removing it")
        conn.execute("DELETE FROM repos WHERE id = ?", (repo_id,))


def _path_key(path: str) -> str:
    """Compare paths the way the host file system does, without changing display."""
    return os.path.normcase(os.path.normpath(path))


def _existing_dir(path: str) -> str:
    if not isinstance(path, str) or not path.strip():
        raise ConfigError("Directory path cannot be empty")
    resolved = str(Path(path).expanduser().resolve())
    if not os.path.isdir(resolved):
        raise ConfigError(f"Directory does not exist: {resolved}")
    return resolved


@contextmanager
def _session(path: Path):
    conn = _connect(path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    apply_migrations(conn)
    return conn


def _load(conn: sqlite3.Connection, repo_id: int) -> RepoSpec:
    row = conn.execute(
        """
        SELECT repos.id, repos.name, repos.branch, repos.enabled, repos.position,
               repos.directory_id, directories.path
        FROM repos
        JOIN directories ON directories.id = repos.directory_id
        WHERE repos.id = ?
        """,
        (repo_id,),
    ).fetchone()
    if row is None:
        raise ConfigError("Repository not found in catalog")
    return _spec(row)


def _spec(row: sqlite3.Row) -> RepoSpec:
    return _spec_from(
        row["id"],
        row["name"],
        row["path"],
        row["branch"],
        bool(row["enabled"]),
        row["position"],
        row["directory_id"],
    )


def _spec_from(repo_id: int, name: str, root: str, branch: str, enabled: bool, order: int, directory_id: int) -> RepoSpec:
    return RepoSpec(
        name=name,
        root=root,
        branch=branch,
        enabled=enabled,
        order=order,
        id=repo_id,
        directory_id=directory_id,
    )