# Contributing

Thanks for helping improve Rocky Workbench. Chinese documentation: [README.zh-CN.md](README.zh-CN.md).

## Development setup

- Python 3.11+
- Local `git`
- No third-party Python packages at runtime (stdlib only); CI tooling is pinned in `requirements-dev.txt`

```bash
python3 -m unittest discover -s tests
python3 -m workbench serve
```

Optional local parity with CI:

```bash
python3 -m pip install -r requirements-dev.txt
ruff check .
python3 scripts/ci_checks.py
python3 scripts/check_version.py
python3 -m build
```

CI runs the suite on Python 3.11–3.14 (Ubuntu) and 3.13 (macOS), plus lint, repository checks, a wheel install smoke test, and the required `ci-ok` check for pushes and PRs to `main`.

## Before you open a PR

1. Keep the project dependency-free unless there is a strong reason and discussion first.
2. UI and CLI must keep the **same sync semantics** (`workbench/repos/git.py`). Add or update tests under `tests/`, especially `tests/test_git_safety.py` for checkout / skip / fast-forward behavior.
3. Schema changes go in a **new** numbered file under `workbench/migrations/` (for example `002_add_….sql`). Do not edit migrations that already shipped. Startup applies pending files automatically via `workbench/repos/migrate.py`.
4. Web copy goes in `workbench/web/i18n/locales.js` for **both** `en` and `zh-CN`. CLI, API payloads, and server logs stay English; prefer stable `kind` / `detail_code` over locale-specific strings in Python.
5. Language switcher labels (README links and the in-app language menu) use **endonyms** — the language’s own name (`English`, `简体中文`, future `日本語`, etc.) — and stay the same in every locale. Do not translate those labels into the active UI language.
6. If user-facing behavior or docs change, update **both** [README.md](README.md) and [README.zh-CN.md](README.zh-CN.md).
7. Prefer small, focused PRs with a clear description of the problem and the fix.

## Releasing

See [docs/release.md](docs/release.md). Release tags (`v*`) are protected by a ruleset and `release.yml` fails when the tag does not match `workbench.__version__`.

## Where to look

See the **Development** section in [README.md](README.md) for the “change → file” map and how to add a sidebar page.

## Security

Do not file public issues for vulnerabilities. Follow [SECURITY.md](SECURITY.md).

## License

By contributing, you agree that your contributions are licensed under the MIT License ([LICENSE](LICENSE)).
