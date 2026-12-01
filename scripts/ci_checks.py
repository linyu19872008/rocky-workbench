#!/usr/bin/env python3
"""Check invariants shared by the Python code, SQL migrations, and web UI."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB_ROOT = ROOT / "workbench" / "web"
LOCALES_FILE = WEB_ROOT / "i18n" / "locales.js"
INDEX_FILE = WEB_ROOT / "index.html"
MIGRATIONS_DIR = ROOT / "workbench" / "migrations"
README_FILES = (ROOT / "README.md", ROOT / "README.zh-CN.md")

LOCALE_START = re.compile(r'^  (?:"(?P<quoted>[\w-]+)"|(?P<plain>\w+)): \{$')
LOCALE_END = re.compile(r"^  \},?$")
LOCALE_ENTRY = re.compile(r'^    "((?:[^"\\]|\\.)*)": "((?:[^"\\]|\\.)*)",?$')
PLACEHOLDER = re.compile(r"\{[^{}]+\}")
MIGRATION_FILE = re.compile(r"^(?P<number>\d{3})_[a-z0-9_]+\.sql$")
ASSET_REF = re.compile(r'(?:src|href)="(?P<path>/[^"#]*)"')
HTML_REF = re.compile(r'(?:src|href)="([^"]+)"')
MD_LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)")
REF_PREFIXES = ("https://", "http://", "mailto:", "#")


def _decode(text: str, number: int) -> str:
    try:
        return json.loads(f'"{text}"')
    except json.JSONDecodeError as exc:
        raise ValueError(f"{LOCALES_FILE}:{number}: invalid string escape: {exc}") from exc


def parse_locales() -> dict[str, dict[str, str]]:
    catalogs: dict[str, dict[str, str]] = {}
    current: str | None = None
    for number, line in enumerate(LOCALES_FILE.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        if current is None:
            start = LOCALE_START.match(line)
            if start is None:
                continue
            current = start.group("quoted") or start.group("plain")
            if current in catalogs:
                raise ValueError(f"{LOCALES_FILE}:{number}: duplicate locale {current!r}")
            catalogs[current] = {}
            continue
        if LOCALE_END.match(line):
            current = None
            continue
        entry = LOCALE_ENTRY.match(line)
        if entry is None:
            raise ValueError(
                f'{LOCALES_FILE}:{number}: expected one "key": "value" line, got {line.strip()!r}'
            )
        key = _decode(entry.group(1), number)
        value = _decode(entry.group(2), number)
        if key in catalogs[current]:
            raise ValueError(f"{LOCALES_FILE}:{number}: duplicate key {key!r} in {current!r}")
        catalogs[current][key] = value
    if current is not None:
        raise ValueError(f"{LOCALES_FILE}: unterminated locale {current!r}")
    if len(catalogs) < 2:
        raise ValueError(f"{LOCALES_FILE}: expected at least two locales")
    return catalogs


def check_locales() -> str:
    catalogs = parse_locales()
    names = sorted(catalogs)
    base = names[0]
    base_keys = set(catalogs[base])
    problems: list[str] = []
    for name in names[1:]:
        keys = set(catalogs[name])
        for key in sorted(base_keys - keys):
            problems.append(f"{name} is missing key {key!r}")
        for key in sorted(keys - base_keys):
            problems.append(f"{name} has extra key {key!r}")
        for key in sorted(base_keys & keys):
            expected = sorted(PLACEHOLDER.findall(catalogs[base][key]))
            actual = sorted(PLACEHOLDER.findall(catalogs[name][key]))
            if expected != actual:
                problems.append(f"{name} key {key!r} placeholders {actual} != {expected}")
    if problems:
        raise ValueError("; ".join(problems))
    return f"{len(names)} locales, {len(base_keys)} keys"


def check_migrations() -> str:
    paths = sorted(MIGRATIONS_DIR.glob("*.sql"))
    if not paths:
        raise ValueError(f"{MIGRATIONS_DIR}: no migrations found")
    numbers: list[int] = []
    for path in paths:
        match = MIGRATION_FILE.match(path.name)
        if match is None:
            raise ValueError(f"{path}: expected NNN_lowercase_name.sql")
        numbers.append(int(match.group("number")))
    numbers.sort()
    if len(set(numbers)) != len(numbers):
        raise ValueError(f"{MIGRATIONS_DIR}: duplicate migration numbers {numbers}")
    expected = list(range(1, len(numbers) + 1))
    if numbers != expected:
        raise ValueError(f"{MIGRATIONS_DIR}: numbering must be contiguous from 001, got {numbers}")
    return f"{len(numbers)} migration(s)"


def check_menus() -> str:
    sys.path.insert(0, str(ROOT))
    from workbench.registry import MENUS

    problems: list[str] = []
    for menu in MENUS:
        menu_id = menu.get("id")
        if not menu_id:
            problems.append(f"menu {menu!r} has no id")
            continue
        if not menu.get("label"):
            problems.append(f"menu {menu_id!r} has no label")
        if menu.get("href") != f"#/{menu_id}":
            problems.append(f"menu {menu_id!r} href must be '#/{menu_id}', got {menu.get('href')!r}")
        page = WEB_ROOT / "pages" / f"{menu_id}.js"
        if not page.is_file():
            problems.append(f"menu {menu_id!r} has no page script {page.relative_to(ROOT)}")
        elif f"window.workbenchPages.{menu_id} =" not in page.read_text(encoding="utf-8"):
            problems.append(f"{page.relative_to(ROOT)} does not register window.workbenchPages.{menu_id}")
    if problems:
        raise ValueError("; ".join(problems))
    return f"{len(MENUS)} menu(s)"


def check_static_assets() -> str:
    references = sorted(set(ASSET_REF.findall(INDEX_FILE.read_text(encoding="utf-8"))))
    problems: list[str] = []
    web_root = WEB_ROOT.resolve()
    for reference in references:
        target = (WEB_ROOT / reference.lstrip("/")).resolve()
        try:
            target.relative_to(web_root)
        except ValueError:
            problems.append(f"{reference} points outside {WEB_ROOT}")
            continue
        if not target.is_file():
            problems.append(f"{reference} does not exist")
    if problems:
        raise ValueError("; ".join(problems))
    return f"{len(references)} asset reference(s)"


def relative_refs(text: str) -> list[tuple[int, str]]:
    found: list[tuple[int, str]] = []
    in_fence = False
    for number, line in enumerate(text.splitlines(), 1):
        if line.strip().startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        for reference in [*HTML_REF.findall(line), *MD_LINK.findall(line)]:
            if not reference.startswith(REF_PREFIXES):
                found.append((number, reference))
    return found


def check_readme_refs() -> str:
    problems: list[str] = []
    for path in README_FILES:
        for number, reference in relative_refs(path.read_text(encoding="utf-8")):
            problems.append(f"{path.relative_to(ROOT)}:{number}: relative reference {reference!r}")
    if problems:
        raise ValueError("; ".join(problems))
    return f"{len(README_FILES)} README(s)"


CHECKS = (
    ("locales", check_locales),
    ("migrations", check_migrations),
    ("menus", check_menus),
    ("static assets", check_static_assets),
    ("readme refs", check_readme_refs),
)


def main() -> int:
    failed = False
    for name, check in CHECKS:
        try:
            detail = check()
        except ValueError as exc:
            failed = True
            print(f"FAIL {name}: {exc}")
        else:
            print(f"OK   {name}: {detail}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
