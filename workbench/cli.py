"""命令行入口。python3 -m workbench 转到这里。"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from workbench.repos.config_file import ConfigError, adopt_legacy_db, default_db_path
from workbench.repos.store import ensure_ready, list_repos
from workbench.repos.git import Outcome, status_one, sync_one
from workbench.repos.service import DEFAULT_JOBS, KINDS, run_all, select_specs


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
        target = ordered[index].target or "无法确定目标"
        run: list[Outcome] = []
        while index < len(ordered) and (ordered[index].target or "无法确定目标") == target:
            run.append(ordered[index])
            index += 1
        print(f"\n{target}    {len(run)} 个")
        print(f"  {pad('仓库', 26)}{pad('当前', 24)}说明")
        for outcome in run:
            print(f"  {pad(outcome.spec.name, 26)}{pad(outcome.current, 24)}{outcome.detail}")
    switch = sum(1 for outcome in results if outcome.will_switch)
    skip = sum(1 for outcome in results if outcome.will_skip)
    failed = sum(1 for outcome in results if outcome.kind == "failed")
    print(f"\n共 {len(results)} 个仓库，将切换 {switch} 个，同步会跳过 {skip} 个，无法访问或配置有误 {failed} 个")


def print_sync_summary(results: list[Outcome]) -> None:
    print()
    counts: list[str] = []
    for kind, label in KINDS:
        items = sorted((outcome for outcome in results if outcome.kind == kind), key=lambda outcome: outcome.spec.name)
        counts.append(f"{label} {len(items)}")
        if not items:
            continue
        print(f"{label}（{len(items)}）")
        for outcome in items:
            extra = f"    {outcome.detail}" if outcome.detail else ""
            print(f"  {outcome.spec.name}{extra}")
        print()
    print("，".join(counts))


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="rocky-workbench",
        description="Rocky Workbench：按清单切换各仓库的目标分支，并只做快进拉取。",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "示例:\n"
            "  python3 -m workbench status\n"
            "  python3 -m workbench status api-mall-v2\n"
            "  python3 -m workbench status --no-fetch\n"
            "  python3 -m workbench sync\n"
            "  python3 -m workbench sync api-mall-v2 vue-manage\n"
            "  python3 -m workbench serve\n"
            "\n"
            "Python 包名仍是 workbench，所以命令用 python3 -m workbench。\n"
            "清单在 data/workbench.db。每条记录有自己的目标分支。\n"
            "分支写 stay 表示停在当前分支，只做快进拉取。\n"
            "有本地改动、正在合并或变基的仓库会跳过。\n"
            "本地提交和远端分叉时会停下来，不会自动合并，也不会覆盖工作区。"
        ),
    )
    parser.add_argument("--db", type=Path, default=default_db_path(), help="清单数据库，默认是 data/workbench.db")
    sub = parser.add_subparsers(dest="command", required=True)

    status = sub.add_parser("status", help="查看当前分支和目标分支，不切换、不合并")
    status.add_argument("names", nargs="*", help="仓库名，不写就是全部启用的仓库")
    status.add_argument("--jobs", type=int, default=DEFAULT_JOBS, help=f"同时访问远端的仓库数，默认 {DEFAULT_JOBS}")
    status.add_argument("--no-fetch", action="store_true", help="不访问远端，只用本地已有的 origin 记录")

    sync = sub.add_parser("sync", help="切到目标分支并快进更新")
    sync.add_argument("names", nargs="*", help="仓库名，不写就是全部启用的仓库")
    sync.add_argument("--jobs", type=int, default=DEFAULT_JOBS, help=f"同时处理的仓库数，默认 {DEFAULT_JOBS}")

    serve = sub.add_parser("serve", help="打开本机 Rocky Workbench 页面")
    serve.add_argument("--host", default="127.0.0.1", help="监听地址，默认只对本机开放")
    serve.add_argument("--port", type=int, default=8765, help="端口，默认 8765")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    adopt_legacy_db(args.db)
    if getattr(args, "jobs", 1) < 1:
        die("--jobs 至少为 1")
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
        scope = "（不访问远端）" if args.no_fetch else ""
        print(f"查看 {len(specs)} 个仓库{scope}", flush=True)
        progress = "quiet" if args.no_fetch else "status"
        results = _run_cli(specs, args.jobs, lambda spec: status_one(spec, fetch=not args.no_fetch), progress)
        print_status(results)
        return 0

    print(f"开始同步 {len(specs)} 个仓库，最多 {args.jobs} 个同时进行", flush=True)
    results = _run_cli(specs, args.jobs, sync_one, "sync")
    print_sync_summary(results)
    if any(outcome.kind in {"missing", "failed"} for outcome in results):
        return 1
    return 0


def _run_cli(specs, jobs: int, worker, progress: str) -> list[Outcome]:
    total = len(specs)
    done = 0

    def on_result(outcome: Outcome) -> None:
        nonlocal done
        done += 1
        if progress == "sync":
            label = dict(KINDS).get(outcome.kind, "失败")
            suffix = f"  {outcome.detail}" if outcome.detail else ""
            print(f"{pad(label, 8)}{pad(outcome.spec.name, 26)}{suffix}", flush=True)
        elif progress == "status":
            print(f"[{done}/{total}] {outcome.spec.name}", flush=True)

    return run_all(specs, jobs, worker, on_result if progress != "quiet" else None)
