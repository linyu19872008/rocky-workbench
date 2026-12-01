# Security Policy

## Supported versions

Security fixes are applied on the default `main` branch only. There are no long-lived release branches yet.

## What this project is

Rocky Workbench is a **local-only** tool: the HTTP server binds to localhost, and it drives `git` on directories you add to the catalog. It does not run a public service or sync your repos to a third-party backend.

## Reporting a vulnerability

Please **do not** open a public issue for security reports.

Prefer one of:

1. [GitHub Security Advisories](https://github.com/linyu19872008/rocky-workbench/security/advisories/new) for this repository (private disclosure), or
2. Contact the maintainer via GitHub: [@linyu19872008](https://github.com/linyu19872008)

Include enough detail to reproduce (OS, Python version, steps, and impact). You should receive an acknowledgement when practical; fixes are prioritized by severity and whether they affect default local use.

## Non-goals / expected trust boundary

- The tool can read and modify git worktrees you point it at; treat the catalog and the UI as trusted local configuration.
- Folder picking uses `osascript` on macOS and the system dialog on Windows; if it is unavailable, path entry can target any folder the OS user can access.
- Credential prompts are disabled for git (`GIT_TERMINAL_PROMPT=0`); configure git credentials outside this app.
