# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.5.1] - 2026-12-01

### Added

- Sync runs emit per-repository start, heartbeat, and duration events, so the UI
  shows the current repository instead of a silent `0/N`.
- A stalled-work warning appears after 15 seconds without repository progress.
- The stop button now cancels the server operation and terminates its Git process
  tree; sync start/finish/repo outcomes are logged with durations.

### Fixed

- Git never reads from the server's stdin; SSH runs with `BatchMode=yes`, and
  HTTPS transfers abort after 30 seconds without progress.
- Git timeouts now kill the full process tree on Windows and POSIX instead of
  leaving child SSH/credential processes holding output pipes.
- Ordinary Git calls time out after 60 seconds; fetches after 180 seconds.

## [0.5.0] - 2026-12-01

### Added

- Native Windows 10/11 x64 support: the folder picker uses the Windows system
  dialog via PowerShell, with typed paths as the always-available fallback.
- Windows CI on Python 3.13, including Git line-ending/long-path configuration.
- Case-insensitive catalog checks for Windows directories and repository names.
- Doctor adapts to Windows: drive-based disk grouping, current-interpreter Python
  detection, readable-directory scanning, and platform-neutral env guidance.

### Changed

- Git subprocesses use explicit UTF-8 decoding and enable `core.quotepath=false`;
  Windows runs also enable `core.longpaths=true` and disable interactive
  credential prompts.
- CLI output replaces unencodable characters instead of failing on legacy
  Windows consoles.
- README, SECURITY, and PyPI classifiers declare Windows support.

## [0.4.0] - 2026-12-01

### Added

- Environment Doctor: read-only checks for tools, catalog directories, repositories,
  environment-variable presence, configured ports, certificates, disk space, and
  optional remote/gh reachability.
- `rocky-workbench doctor` with `--json`, `--network`, `--strict`, and `--manifest`.
- A Doctor sidebar page with exception-first filters, manual runs, local result
  caching, stale/network-condition indicators, and compact pass/skip views.
- One workspace manifest at `data/rocky-workbench.toml`; `[[directory]]` sections
  describe multiple catalog directories.
- Disk checks grouped per file system, showing free/total space and percentage.
- Read-only catalog queries for Doctor so it never migrates or writes the catalog.

### Fixed

- Disk space is no longer reported once per directory; each file system appears once.

## [0.3.1] - 2026-12-01

### Fixed

- README images and links use absolute URLs so the PyPI project page renders the
  logo and links correctly.
- `scripts/ci_checks.py` rejects relative README references.

## [0.3.0] - 2026-12-01

### Added

- PyPI distribution with trusted publishing; `pipx install rocky-workbench`
  and `pip install rocky-workbench` are supported.
- A post-publish smoke job installs the released version from PyPI and runs
  `rocky-workbench --version`.

### Changed

- The release workflow publishes to PyPI when `PYPI_ENABLED` is `true`.
- README install instructions recommend PyPI, with checkout runs as the
  alternative.

## [0.2.0] - 2026-12-01

### Added

- Wheel and sdist packaging with a `rocky-workbench` console entry point.
- Installed runs use the platform user data directory; `ROCKY_WORKBENCH_DB` overrides it.
- Wheel install smoke test in CI and a tag-driven release workflow.

### Changed

- Migrations moved from `sql/migrations/` to `workbench/migrations/` and now ship inside the package.
- The default catalog is `data/workbench.db` in a source checkout and a per-user data file when installed.

## [0.1.0] - 2026-12-01

### Added

- Local web UI and CLI share one SQLite repository catalog.
- Check and sync switch to the configured target branch and fast-forward only;
  dirty, diverged, and missing-branch repos are skipped.
- English and Simplified Chinese UI strings, theme switching, and per-row actions.
- Numbered, forward-only SQL migrations applied on startup.
- CI across Python 3.11–3.14 on Ubuntu and 3.13 on macOS, with ruff, repository
  invariant checks, coverage reporting, and a required `ci-ok` gate.
- `python3 -m workbench --version`.

[Unreleased]: https://github.com/linyu19872008/rocky-workbench/compare/v0.5.1...HEAD
[0.5.1]: https://github.com/linyu19872008/rocky-workbench/releases/tag/v0.5.1
[0.5.0]: https://github.com/linyu19872008/rocky-workbench/releases/tag/v0.5.0
[0.4.0]: https://github.com/linyu19872008/rocky-workbench/releases/tag/v0.4.0
[0.3.1]: https://github.com/linyu19872008/rocky-workbench/releases/tag/v0.3.1
[0.3.0]: https://github.com/linyu19872008/rocky-workbench/releases/tag/v0.3.0
[0.2.0]: https://github.com/linyu19872008/rocky-workbench/releases/tag/v0.2.0
[0.1.0]: https://github.com/linyu19872008/rocky-workbench/releases/tag/v0.1.0
