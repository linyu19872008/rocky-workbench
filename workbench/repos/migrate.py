"""Apply numbered SQL migrations shipped inside the package."""

from __future__ import annotations

import re
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from workbench.repos.config_file import ConfigError

_MIGRATION_NAME = re.compile(r"^(\d+)_(.+)\.sql$", re.IGNORECASE)


def migrations_dir(*, root: Path | None = None) -> Path:
    """Return the packaged migration directory, or ``root/migrations`` for tests."""
    if root is not None:
        return Path(root) / "migrations"
    return Path(__file__).resolve().parents[1] / "migrations"


def apply_migrations(conn: sqlite3.Connection, *, root: Path | None = None) -> None:
    """Apply pending *.sql files in order. Forward-only; no downgrade."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            applied_at TEXT NOT NULL
        )
        """
    )
    conn.commit()

    applied = {int(row[0]) for row in conn.execute("SELECT version FROM schema_migrations")}
    pending = _pending_migrations(migrations_dir(root=root), applied)
    for version, name, path in pending:
        sql = path.read_text(encoding="utf-8")
        try:
            conn.execute("BEGIN")
            for statement in _statements(sql):
                conn.execute(statement)
            conn.execute(
                "INSERT INTO schema_migrations (version, name, applied_at) VALUES (?, ?, ?)",
                (version, name, datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")),
            )
            conn.commit()
        except Exception as exc:
            conn.rollback()
            raise ConfigError(f"Migration failed ({name}): {exc}") from exc


def _pending_migrations(directory: Path, applied: set[int]) -> list[tuple[int, str, Path]]:
    if not directory.is_dir():
        raise ConfigError(f"Migration directory not found: {directory}")
    items: list[tuple[int, str, Path]] = []
    seen: set[int] = set()
    for path in sorted(directory.glob("*.sql")):
        match = _MIGRATION_NAME.match(path.name)
        if match is None:
            raise ConfigError(f"Invalid migration filename: {path.name} (expected NNN_name.sql)")
        version = int(match.group(1))
        if version in seen:
            raise ConfigError(f"Duplicate migration version: {version}")
        seen.add(version)
        if version not in applied:
            items.append((version, path.name, path))
    items.sort(key=lambda item: item[0])
    return items


def _statements(sql: str) -> list[str]:
    """Split a migration file into executable statements (no procedure bodies expected)."""
    lines: list[str] = []
    for line in sql.splitlines():
        stripped = line.strip()
        if stripped.startswith("--"):
            continue
        lines.append(line)
    cleaned = "\n".join(lines)
    parts = []
    for chunk in cleaned.split(";"):
        statement = chunk.strip()
        if statement:
            parts.append(statement)
    return parts