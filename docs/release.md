# Release process

## Versioning

The project follows [Semantic Versioning](https://semver.org/) with the usual
`0.x` caveat: while the major version is `0`, a minor bump may include breaking
CLI, API, or database changes. `workbench.__version__` is the single source of
truth; `pyproject.toml` reads it dynamically and release tags must match it.

| Change | `0.x` | `1.x+` |
|---|---|---|
| Breaking CLI / API / DB change | minor | major |
| New feature | minor | minor |
| Fix | patch | patch |
| Dropping a supported Python version | minor | major |

Pre-1.0 only the latest minor is supported. After 1.0, the previous minor gets
security fixes only, and removals follow at least one minor of deprecation.

## Checklist

1. Update `workbench/__init__.py` and add a `CHANGELOG.md` section.
2. Open a PR to `main`; wait for the required `ci-ok` check.
3. Squash-merge; wait for the `main` push CI run.
4. Create an annotated tag on the merge commit:
   `git tag -a vX.Y.Z -m "Rocky Workbench vX.Y.Z"` and `git push origin vX.Y.Z`.
5. `release.yml` verifies `vX.Y.Z == workbench.__version__`, runs the tests,
   builds the wheel/sdist, installs the wheel in a clean venv, attaches the
   artifacts to the GitHub Release, and publishes to PyPI only when
   `PYPI_ENABLED` is `true`.
6. Smoke-test the installed package:
   `pipx install rocky-workbench` (or the release wheel), then
   `rocky-workbench --version` and `rocky-workbench serve`.

Never move or delete a published tag. If a release is wrong, ship the next
patch version instead.

## Tag protection

A tag ruleset named `immutable release tags` protects `refs/tags/v*`:

- `deletion`: published tags cannot be deleted
- `non_fast_forward`: tags cannot be moved to another commit
- no bypass actors

To repair a genuinely broken tag, temporarily disable the ruleset
(Settings → Rules, or the rulesets API), fix the tag, then re-enable it and
record why in the release notes. Do not leave the ruleset disabled.

## PyPI trusted publishing

The `pypi` job is enabled when the repository variable `PYPI_ENABLED` is
`true` (it is set for this repository). Both sides must stay in sync:

1. On PyPI, add a **pending publisher** for a new project:
   - owner: `linyu19872008`
   - repository: `rocky-workbench`
   - workflow: `release.yml`
   - environment: `pypi`
2. In GitHub, create the `pypi` environment (no secrets needed) and set the
   repository variable `PYPI_ENABLED=true`.
3. Push the next `v*` tag. The job requests an OIDC token and publishes without
   storing an API token.

Use TestPyPI first if you want a dry run; it needs a separate publisher and
workflow/environment. If `PYPI_ENABLED` is unset, releases are GitHub-only.
The `pypi-smoke` job installs the published version from PyPI after upload and
fails the release when the artifact is not installable.

## 1.0.0 gate

- [ ] `pipx install rocky-workbench` works from PyPI
- [ ] wheel contains `workbench/web/**` and `workbench/migrations/**`
- [ ] default catalog path is writable in installed mode, with `--db` and
      `ROCKY_WORKBENCH_DB` overrides
- [ ] CLI commands, flags, and exit codes are documented and frozen
- [ ] `/api/*` breaking changes are versioned or explicitly frozen
- [ ] a 0.x catalog upgrades to 1.0 through the migration chain
- [ ] `CHANGELOG.md`, release workflow, tag ruleset, and version check are active
- [ ] supported platforms and Python versions are documented (Windows requires
      CI plus the manual VM checklist)

## Database rules

- Migration files are append-only; shipped files are never edited.
- Within `1.x`, migrations are additive. Destructive changes require a major
  bump and an explicit upgrade path.
- `schema_migrations` records applied versions, so moving migration files does
  not re-run them.
