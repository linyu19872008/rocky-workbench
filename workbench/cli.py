"""CLI entry point. python3 -m workbench delegates here."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from workbench import __version__
from workbench.repos.config_file import ConfigError, adopt_legacy_db, default_db_path
from workbench.repos.git import Outcome, status_one, sync_one
from workbench.repos.service import DEFAULT_JOBS, KINDS, run_all, select_specs
from workbench.repos.store import ensure_ready, list_repos


def _configure_stdio() -> None:
    """Avoid UnicodeEncodeError on legacy Windows consoles; keep the host encoding."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass


def die(message: str, code: int = 2) -> None:
    print(message, file=sys.stderr)
    raise SystemExit(code)


def display_width(text: str) -> int:
    width = 0
    for char in text:
        width += 2 if ord(char) > 0x2E80 else 1
    return width


def pad(text: str, width: int) -> str:
    gap = width - display_width(text)
    if gap < 1:
        return text + " "
    return text + (" " * gap)


def print_status(results: list[Outcome]) -> None:
    ordered = sorted(results, key=lambda outcome: outcome.spec.order)
    index = 0
    while index < len(ordered):
        target = ordered[index].target or "unknown target"
        run: list[Outcome] = []
        while index < len(ordered) and (ordered[index].target or "unknown target") == target:
            run.append(ordered[index])
            index += 1
        print(f"\n{target}    {len(run)} repo(s)")
        print(f"  {pad('Repository', 26)}{pad('Current', 24)}Details")
        for outcome in run:
            print(f"  {pad(outcome.spec.name, 26)}{pad(outcome.current, 24)}{outcome.detail}")
    switch = sum(1 for outcome in results if outcome.will_switch)
    skip = sum(1 for outcome in results if outcome.will_skip)
    failed = sum(1 for outcome in results if outcome.kind == "failed")
    print(
        f"\n{len(results)} repo(s): {switch} will switch, "
        f"{skip} sync skipped, {failed} inaccessible or misconfigured"
    )


def print_sync_summary(results: list[Outcome]) -> None:
    print()
    counts: list[str] = []
    for kind, label in KINDS:
        items = sorted((outcome for outcome in results if outcome.kind == kind), key=lambda outcome: outcome.spec.name)
        counts.append(f"{label} {len(items)}")
        if not items:
            continue
        print(f"{label} ({len(items)})")
        for outcome in items:
            extra = f"    {outcome.detail}" if outcome.detail else ""
            print(f"  {outcome.spec.name}{extra}")
        print()
    print(", ".join(counts))


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="rocky-workbench",
        description="Rocky Workbench: switch repos to target branches and fast-forward pull only.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Examples:\n"
            "  python3 -m workbench status\n"
            "  python3 -m workbench status api-mall-v2\n"
            "  python3 -m workbench status --no-fetch\n"
            "  python3 -m workbench sync\n"
            "  python3 -m workbench sync api-mall-v2 vue-manage\n"
            "  python3 -m workbench serve\n"
            "  python3 -m workbench doctor\n"
            "\n"
            "The Python package is still named workbench, so use python3 -m workbench.\n"
            "Catalog defaults to data/workbench.db in a checkout, or the user data directory when installed.\n"
            "Each row has its own target branch.\n"
            "Set branch to stay to remain on the current branch and only fast-forward.\n"
            "Repos with local changes or in-progress merge/rebase are skipped.\n"
            "Diverged local and remote histories stop sync — no auto-merge or worktree overwrite."
        ),
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument(
        "--db",
        type=Path,
        default=default_db_path(),
        help="Catalog database (default: data/workbench.db in a checkout, user data dir when installed)",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    status = sub.add_parser("status", help="Show current and target branches without switching or merging")
    status.add_argument("names", nargs="*", help="Repository names; omit for all enabled repos")
    status.add_argument("--jobs", type=int, default=DEFAULT_JOBS, help=f"Parallel remote fetches (default {DEFAULT_JOBS})")
    status.add_argument("--no-fetch", action="store_true", help="Skip remote; use local origin refs only")

    sync = sub.add_parser("sync", help="Switch to target branch and fast-forward update")
    sync.add_argument("names", nargs="*", help="Repository names; omit for all enabled repos")
    sync.add_argument("--jobs", type=int, default=DEFAULT_JOBS, help=f"Parallel repos to process (default {DEFAULT_JOBS})")

    serve = sub.add_parser("serve", help="Start local Rocky Workbench web UI")
    serve.add_argument("--host", default="127.0.0.1", help="Bind address (localhost only by default)")
    serve.add_argument("--port", type=int, default=8765, help="Port (default 8765)")

    doctor = sub.add_parser("doctor", help="Check tools, repositories, ports, and configuration")
    doctor.add_argument("--json", action="store_true", help="Print a stable JSON report")
    doctor.add_argument("--network", action="store_true", help="Also check remotes and gh authentication")
    doctor.add_argument("--strict", action="store_true", help="Treat warnings as failures")
    doctor.add_argument("--manifest", type=Path, default=None, help="Override the default manifest path")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    args = parse_args(sys.argv[1:] if argv is None else argv)
    if args.command == "doctor":
        from workbench.doctor.runner import run_doctor

        try:
            report = run_doctor(args.db, network=args.network, manifest_path=args.manifest)
        except Exception as exc:
            die(f"Doctor failed: {exc}")
        if args.json:
            print(json.dumps(report.as_dict(), ensure_ascii=False, indent=2))
        else:
            print_report(report)
        if report.has_failures() or (args.strict and report.has_warnings()):
            return 1
        return 0
    adopt_legacy_db(args.db)
    if getattr(args, "jobs", 1) < 1:
        die("--jobs must be at least 1")
    if args.command == "serve":
        from workbench.server import serve

        serve(args.host, args.port, args.db)
        return 0

    try:
        ensure_ready(args.db)
        specs = select_specs(list_repos(args.db, enabled_only=True), args.names)
    except ConfigError as exc:
        die(str(exc))

    if args.command == "status":
        scope = " (no fetch)" if args.no_fetch else ""
        print(f"Checking {len(specs)} repo(s){scope}", flush=True)
        progress = "quiet" if args.no_fetch else "status"
        results = _run_cli(specs, args.jobs, lambda spec: status_one(spec, fetch=not args.no_fetch), progress)
        print_status(results)
        return 0

    print(f"Syncing {len(specs)} repo(s), up to {args.jobs} in parallel", flush=True)
    results = _run_cli(specs, args.jobs, sync_one, "sync")
    print_sync_summary(results)
    if any(outcome.kind in {"missing", "failed"} for outcome in results):
        return 1
    return 0


def print_report(report) -> None:
    counts = report.summary()
    print(
        f"Doctor  {counts['fail']} fail · {counts['warn']} warn · "
        f"{counts['pass']} pass · {counts['skip']} skip  ({report.duration_ms} ms)"
    )
    print(f"manifest: {report.manifest_path}")
    current = None
    for check in report.sorted_checks():
        if check.category != current:
            current = check.category
            print(f"\n[{current}]")
        print(f"  {check.severity.upper():5} {check.title}")
        if check.detail:
            print(f"        {check.detail}")
        if check.fix:
            print(f"        fix: {check.fix}")


def _run_cli(specs, jobs: int, worker, progress: str) -> list[Outcome]:
    total = len(specs)
    done = 0

    def on_result(outcome: Outcome) -> None:
        nonlocal done
        done += 1
        if progress == "sync":
            label = dict(KINDS).get(outcome.kind, "Failed")
            suffix = f"  {outcome.detail}" if outcome.detail else ""
            print(f"{pad(label, 8)}{pad(outcome.spec.name, 26)}{suffix}", flush=True)
        elif progress == "status":
            print(f"[{done}/{total}] {outcome.spec.name}", flush=True)

    return run_all(specs, jobs, worker, on_result if progress != "quiet" else None)