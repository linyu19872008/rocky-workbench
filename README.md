<div align="center">
  <img src="https://raw.githubusercontent.com/linyu19872008/rocky-workbench/main/workbench/web/icon.png" alt="Rocky Workbench" width="120">
  <h1>Rocky Workbench</h1>
  <p>
    <a href="https://github.com/linyu19872008/rocky-workbench/actions/workflows/ci.yml"><img src="https://github.com/linyu19872008/rocky-workbench/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
    <a href="https://pypi.org/project/rocky-workbench/"><img src="https://img.shields.io/pypi/v/rocky-workbench" alt="PyPI version"></a>
    <a href="https://github.com/linyu19872008/rocky-workbench/blob/main/LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue.svg" alt="License: MIT"></a>
  </p>
  <p><strong>English</strong> | <a href="https://github.com/linyu19872008/rocky-workbench/blob/main/README.zh-CN.md">简体中文</a></p>
</div>

## What it is

A local workbench that checks out each enabled repo to its target branch and **fast-forwards only**. The UI and CLI share one SQLite catalog.

- **Does:** manage repos by directory, check whether they are behind, fast-forward sync, pause or remove catalog rows (never deletes on-disk repos)
- **Does not:** force-push, auto-merge diverged histories, touch repos outside the catalog, overwrite dirty worktrees
- The server listens on localhost only (`127.0.0.1` / `localhost` / `::1`)
- Repository name: `rocky-workbench`. Python package entrypoint: `python3 -m workbench …`
- **UI** supports English and Simplified Chinese (browser default, then your choice). **CLI, API responses, and server logs are English-only.**

## Quick start

**Requirements**

- Python 3.11+, standard library only
- `git` installed locally; remote name `origin`
- **Choose folder…** uses macOS `osascript` or the Windows system dialog; on other platforms, type the path
- Windows 10/11 x64 is supported; use `py -3 -m workbench …` when `python3` is not on PATH

Install from PyPI:

```bash
pipx install rocky-workbench
rocky-workbench serve
```

Or run from a checkout without installing:

```bash
python3 -m workbench serve
```

Open http://127.0.0.1:8765/ (the terminal prints the real URL). Another port: `python3 -m workbench serve --port 8766`. Stop with Ctrl+C.

On first launch the catalog is empty:

1. Click **Add** and pick a code directory (system folder dialog or typed path). If the dialog is unavailable, the path field remains usable.
2. Select repos, set the target branch (**Keep current** or **Specific branch**), choose enabled or not, then **Add repos**.
3. Click **Check for updates**. By default it only reads local `origin/*`. To talk to the remote, open the adjacent menu and choose **Also fetch remote**.

Target-branch suggestions come from local branches and existing `origin/*` (no network). You can type a name. **Keep current** stores the target as `stay`.

## Using the UI

The sidebar currently has one item: **Repo sync**. Bottom-left: theme (system / light / dark), language (English / Simplified Chinese), and the data-file path.

**Model:** directory tabs at the top; only one directory is active. Check, sync, filters, and selection apply to the **current directory** only. Under the title: counts for repos, aligned, needs attention, and last check time.

| Action | Scope |
|---|---|
| **Check for updates** | Enabled repos in the current directory; local-only by default; menu can **Also fetch remote** |
| **Sync N** | Repos in the current directory that need work (failed / dirty / will switch / behind / unchecked) |
| **Sync selected N** | Checked rows |
| Row **Check / Sync / Retry** | That row |
| Search and status filters | Display and selection only; does not change check/sync scope |

**Rules**

- Groups: **Needs attention**, **Aligned**, **Disabled**. Needs attention first; aligned is collapsed by default.
- If a sync would switch branches, hit dirty trees, likely fail, or run before any check, the UI lists targets and reasons and asks to confirm. If never checked, it runs a local check first. Otherwise sync starts immediately.
- Afterward a summary card shows updated / up to date / skipped / failed; failures can be retried.
- Click the target branch to search or type a new name. Enter only fills the input; **Save** writes the catalog.
- Disabled repos skip check/sync but keep their target; re-enable under **Disabled**.
- **Remove from workbench** deletes the catalog row only, not the on-disk repo; disable first.
- Check, sync, and catalog edits run one at a time. Conflicting actions are disabled; scrolling, filtering, and copying paths still work.

## CLI

Run from the project root with `python3 -m workbench`, or use the installed `rocky-workbench` entry point. Put `--db` before the subcommand; other flags after it.

| Command | Purpose |
|---|---|
| `python3 -m workbench status` | Status of enabled repos vs target (fetches by default) |
| `python3 -m workbench status --no-fetch` | No remote access; use local `origin` refs only |
| `python3 -m workbench sync` | Check out the target branch and fast-forward to `origin/<target>` |
| `python3 -m workbench serve` | Open the local UI |
| `python3 -m workbench doctor` | Read-only environment and workspace check |
| `python3 -m workbench --db /path/to/workbench.db status` | Use another catalog file |

```bash
python3 -m workbench status api-mall-v2
python3 -m workbench status --jobs 3          # default concurrency is 6
python3 -m workbench sync api-mall-v2 vue-manage
```

**CLI vs UI (easy to miss)**

- CLI with no repo names: **all enabled** repos in the catalog, **across directories**.
- UI check/sync: **current directory tab** only.
- Both only touch enabled rows. Add / change branch / enable / disable / remove are UI-only; the CLI has no matching subcommands.

From another directory:

```bash
python3 /path/to/rocky-workbench/workbench/__main__.py status
```

## Environment doctor

`doctor` is a read-only check of the machine and the catalog: tools, required env keys (presence only), repositories, configured ports, disk space, certificates, and optional remote/gh checks. It never checks out, fetches, or writes the catalog.

- Config: one `data/rocky-workbench.toml` file for the whole project; multiple catalog directories use `[[directory]]` sections.
- CLI: `python3 -m workbench doctor`, plus `--json`, `--network`, and `--strict`.
- UI: **Doctor** in the sidebar. It does not run on page entry; click **Start check** and results are cached locally.
- Details: [environment-doctor-plan.md](https://github.com/linyu19872008/rocky-workbench/blob/main/docs/environment-doctor-plan.md).

## Sync rules & safety

Sync semantics live in `workbench/repos/git.py` and are shared by UI and CLI.

When it stops:

- Dirty worktree, or merge / rebase / cherry-pick / bisect in progress → **skipped**; branch and worktree unchanged
- Remote has no catalog branch → **missing branch**
- Current branch diverged from remote; fast-forward fails → stay on the old commit
- Local branch you would check out has diverged from remote → stay on the current branch
- Directory missing or no `.git` → **failed**

Other rules:

- `stay`: keep the current checkout; fast-forward only; detached HEAD fails
- After a successful fast-forward, if the local branch has no upstream, set it to `origin/<target>`
- Ordinary `git` calls time out after 60s; fetches after 180s. Git runs non-interactively (`GIT_TERMINAL_PROMPT=0`, SSH `BatchMode=yes`), and sync emits start/heartbeat events plus a cancelable operation.

`sync` summary buckets: up to date, updated, switched, skipped, missing branch, failed.

## Catalog & data

The default catalog depends on how the app runs:

- source checkout: `data/workbench.db` (gitignored, including `-wal` / `-shm`)
- installed package: the platform user data directory
  (`~/Library/Application Support/rocky-workbench/` on macOS,
  `$XDG_DATA_HOME/rocky-workbench/` or `~/.local/share/rocky-workbench/` on Linux,
  `%APPDATA%\rocky-workbench\` on Windows)

Override it with `--db` or `ROCKY_WORKBENCH_DB`. The directory is created as needed. On every open, pending schema migrations under `workbench/migrations/` are applied automatically (forward-only; there is no separate `migrate` command).

If a legacy `workbench.db` still sits at the repo root and `data/` has none, startup moves it (never overwrites an existing `data/` file). An explicit `--db` path is never moved.

| Table | Contents |
|---|---|
| `directories` | Code roots; path unique |
| `repos` | Directory, repo name, target branch, enabled, order; repo name unique per directory |
| `schema_migrations` | Applied migration versions (managed by the migrator) |

Schema changes belong in new numbered files such as `workbench/migrations/002_….sql`. Do not edit migration files that have already shipped.

Repo path is `directory / name`. On add, that path must exist and contain `.git`.

If the same repo name is enabled in more than one directory, CLI name selection and UI check/sync stop with an error. Branch / enable / disable / remove use row ids and can be handled separately.

## Exit codes

Primarily for `sync` (`status` returns 0 when the catalog is valid; a temporarily unreachable remote is noted on that repo’s line).

| Code | Meaning |
|---|---|
| 0 | Finished. Skipping dirty repos still counts as success |
| 1 | At least one repo failed, or the remote lacks the target branch |
| 2 | Bad catalog, or a named repo is not in the catalog; `--jobs` &lt; 1 is also 2 |

## Development

Pushes and PRs to `main` run the suite on Python 3.11–3.14 (Ubuntu) and 3.13 (macOS/Windows), plus lint, repository checks, and a wheel install smoke test via GitHub Actions.

```bash
python3 -m unittest discover -s tests
python3 -m pip install -r requirements-dev.txt
python3 -m build
```

**Where to change what**

| Change | Location |
|---|---|
| Skip / checkout / fast-forward semantics | `workbench/repos/git.py`, plus `tests/test_git_safety.py` |
| HTTP routes, static files, event streams | `workbench/server.py` |
| Selection, concurrency, UI payloads, folder picker | `workbench/repos/service.py` |
| SQLite read/write | `workbench/repos/store.py` |
| Schema migrations | `workbench/migrations/*.sql`, runner `workbench/repos/migrate.py` |
| Environment doctor | `workbench/doctor/`, tests `tests/test_doctor_*.py` |
| Validation, `stay`, default db / legacy move | `workbench/repos/config_file.py` |
| CLI args, terminal output, exit codes | `workbench/cli.py` |
| Sidebar menus | `workbench/registry.py` |
| Shell (menus, theme, language, page loading) | `workbench/web/shell.js` |
| UI i18n | `workbench/web/i18n/` |
| UI primitives (modals, popovers, …) | `workbench/web/ui.js` |
| Repo sync page | `workbench/web/pages/repos.js` |
| Styles | `workbench/web/tokens.css`, `base.css`, `components.css` |

Entrypoint: `workbench/__main__.py` → `workbench.cli`. UI and CLI must keep the same sync outcomes.

**Add a sidebar feature**

1. Add an item to `MENUS` in `workbench/registry.py`: `id`, `label`, `href` (`#/` + same id).
2. Add `workbench/web/pages/<id>.js` exporting `window.workbenchPages.<id> = { mount, unmount }`.
3. Add routes in `workbench/server.py` if needed; keep non-repo logic out of `workbench/repos/`.

`docs/ux-overhaul-plan.md` is a historical UX write-up, not the current spec.

When you change behavior described here, update **both** `README.md` and `README.zh-CN.md`. See also [CONTRIBUTING.md](https://github.com/linyu19872008/rocky-workbench/blob/main/CONTRIBUTING.md), [docs/release.md](https://github.com/linyu19872008/rocky-workbench/blob/main/docs/release.md), and [SECURITY.md](https://github.com/linyu19872008/rocky-workbench/blob/main/SECURITY.md).

## Language

- Web UI: `en` and `zh-CN`. Default follows `navigator.language` / `navigator.languages` (`zh*` → Chinese, otherwise English). Choosing a language stores `workbench-locale` in `localStorage`.
- Use the globe control next to the theme button to switch.
- CLI, HTTP JSON/SSE payloads, and server logs stay English. The UI maps stable `kind` / `detail_code` values to the active locale.

## License

This project is licensed under the MIT License. See [LICENSE](https://github.com/linyu19872008/rocky-workbench/blob/main/LICENSE).
