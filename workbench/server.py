"""Rocky Workbench local server. Listens on 127.0.0.1 only; serves pages and API."""

from __future__ import annotations

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from workbench.registry import MENUS
from workbench.repos.config_file import ConfigError, adopt_legacy_db, default_db_path
from workbench.repos.git import CancelToken
from workbench.repos.service import (
    OperationLock,
    available_repos,
    branch_choices,
    change_branch,
    change_enabled,
    collect_status,
    collect_sync,
    create_directory,
    create_repo,
    maintenance_payload,
    outcome_payload,
    pick_directory,
    remove_repo,
    spec_payload,
    summary_payload,
)
from workbench.repos.store import Directory

WEB_ROOT = Path(__file__).resolve().parent / "web"
OPERATIONS = OperationLock()

MIME = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
}


class WorkbenchHandler(BaseHTTPRequestHandler):
    db_path = default_db_path()

    def do_GET(self) -> None:
        path, query = self._split()
        if path == "/api/menus":
            self._json({"configPath": str(self.db_path), "menus": list(MENUS)})
            return
        if path == "/api/repos":
            self._read_repos()
            return
        if path.startswith("/api/directories/") and path.endswith("/available"):
            directory_id = self._directory_id(path[len("/api/directories/") : -len("/available")])
            if directory_id is None:
                return
            self._available(directory_id)
            return
        marker = "/repos/"
        if path.startswith("/api/directories/") and marker in path and path.endswith("/branches"):
            head, name = path[len("/api/directories/") : -len("/branches")].split(marker, 1)
            directory_id = self._directory_id(head)
            if directory_id is None:
                return
            self._branches(directory_id, unquote(name))
            return
        if path == "/api/repos/status":
            fetch = query.get("fetch", ["1"])[0] != "0"
            names = query.get("name", [])
            self._stream(lambda send: self._run_status(send, names, fetch))
            return
        if path == "/api/doctor/stream":
            network = query.get("network", ["0"])[0] in {"1", "true"}
            self._stream(lambda send: self._run_doctor(send, network))
            return
        if path == "/api/doctor/manifest":
            from workbench.doctor.manifest import default_manifest_path

            manifest = default_manifest_path()
            self._json({"path": str(manifest), "exists": manifest.is_file()})
            return
        self._static(path)

    def do_POST(self) -> None:
        path, _query = self._split()
        try:
            body = self._body()
        except ValueError as exc:
            self._json({"message": str(exc)}, status=400)
            return
        if path == "/api/repos/sync/cancel":
            cancelled = OPERATIONS.cancel_current()
            self._json({"cancelled": cancelled}, status=200 if cancelled else 409)
            return
        if path == "/api/repos/sync":
            names = body.get("names") or []
            if not isinstance(names, list) or not all(isinstance(name, str) for name in names):
                self._json({"message": "names must be a list of repository names"}, status=400)
                return
            self._stream(lambda send: self._run_sync(send, names))
            return
        if path == "/api/directories/pick":
            self._pick_directory()
            return
        if path == "/api/directories":
            directory = body.get("path")
            if not isinstance(directory, str):
                self._json({"message": "path is required"}, status=400)
                return
            self._mutate(lambda: create_directory(self.db_path, directory))
            return
        if path == "/api/repos":
            directory_id = body.get("directoryId")
            name = body.get("name")
            branch = body.get("branch")
            enabled = body.get("enabled", True)
            if not isinstance(directory_id, int) or not isinstance(name, str) or not isinstance(branch, str):
                self._json({"message": "directoryId, name, and branch are required"}, status=400)
                return
            if not isinstance(enabled, bool):
                self._json({"message": "enabled must be a boolean"}, status=400)
                return
            self._mutate(lambda: create_repo(self.db_path, directory_id, name, branch, enabled))
            return
        self._json({"message": "Not found"}, status=404)

    def do_PATCH(self) -> None:
        path, _query = self._split()
        prefix = "/api/repos/"
        if not path.startswith(prefix) or path == "/api/repos/status":
            self._json({"message": "Not found"}, status=404)
            return
        repo_id = self._repo_id(unquote(path[len(prefix) :]))
        if repo_id is None:
            return
        try:
            body = self._body()
        except ValueError as exc:
            self._json({"message": str(exc)}, status=400)
            return
        if "branch" not in body and "enabled" not in body:
            self._json({"message": "branch or enabled is required"}, status=400)
            return
        branch = body.get("branch")
        enabled = body.get("enabled")
        if branch is not None and not isinstance(branch, str):
            self._json({"message": "branch must be a string"}, status=400)
            return
        if enabled is not None and not isinstance(enabled, bool):
            self._json({"message": "enabled must be a boolean"}, status=400)
            return
        if not OPERATIONS.acquire():
            self._json({"message": "Status or sync in progress; wait for it to finish before editing the catalog"}, status=409)
            return
        try:
            spec = None
            if isinstance(branch, str):
                spec = change_branch(self.db_path, repo_id, branch)
            if isinstance(enabled, bool):
                spec = change_enabled(self.db_path, repo_id, enabled)
            if spec is None:
                raise ConfigError("Nothing to update")
            if spec.enabled and isinstance(branch, str):
                rows = collect_status(self.db_path, [spec.name], fetch=False, jobs=1)
                payload = outcome_payload(rows[0]) if rows else spec_payload(spec)
                self._json({"row": payload})
            else:
                self._json({"configPath": str(self.db_path), **maintenance_payload(self.db_path)})
        except ConfigError as exc:
            self._json({"message": str(exc)}, status=400)
            return
        finally:
            OPERATIONS.release()

    def do_DELETE(self) -> None:
        path, _query = self._split()
        prefix = "/api/repos/"
        if not path.startswith(prefix) or path == "/api/repos/status":
            self._json({"message": "Not found"}, status=404)
            return
        repo_id = self._repo_id(unquote(path[len(prefix) :]))
        if repo_id is None:
            return
        self._mutate(lambda: remove_repo(self.db_path, repo_id))

    def _run_status(self, send, names: list[str], fetch: bool) -> None:
        self._run_streamed(
            send,
            "check",
            names,
            lambda on_start, on_result, cancel: collect_status(
                self.db_path,
                names,
                fetch=fetch,
                on_result=on_result,
                on_start=on_start,
                cancel=cancel,
            ),
        )

    def _run_doctor(self, send, network: bool) -> None:
        from workbench.doctor.manifest import default_manifest_path
        from workbench.doctor.runner import run_doctor

        try:
            manifest = default_manifest_path()
            send(
                {
                    "type": "start",
                    "network": network,
                    "manifestPath": str(manifest),
                    "manifestExists": manifest.is_file(),
                }
            )
            report = run_doctor(self.db_path, network=network)
            for check in report.sorted_checks():
                send({"type": "result", "check": check.as_dict()})
            send(
                {
                    "type": "done",
                    "summary": report.summary(),
                    "durationMs": report.duration_ms,
                    "manifestPath": report.manifest_path,
                }
            )
        except Exception as exc:
            send({"type": "error", "message": str(exc)})

    def _run_sync(self, send, names: list[str]) -> None:
        self._run_streamed(
            send,
            "sync",
            names,
            lambda on_start, on_result, cancel: collect_sync(
                self.db_path,
                names,
                on_result=on_result,
                on_start=on_start,
                cancel=cancel,
            ),
        )

    def _run_streamed(self, send, verb: str, names: list[str], runner) -> None:
        if not OPERATIONS.acquire():
            send({"type": "error", "message": "Status or sync in progress; wait for it to finish"})
            return
        token = CancelToken()
        OPERATIONS.set_current(token)
        started_at = time.monotonic()
        active: set[str] = set()
        starts: dict[str, float] = {}
        state = threading.Lock()
        stop = threading.Event()

        def emit(payload: dict) -> bool:
            try:
                send(payload)
                return True
            except (BrokenPipeError, ConnectionResetError):
                token.cancel()
                stop.set()
                return False

        def on_start(spec) -> None:
            with state:
                active.add(spec.name)
                starts[spec.name] = time.monotonic()
            print(f"[{verb}] start {spec.name}", flush=True)
            if not emit({"type": "repo_start", "name": spec.name, "phase": verb, "at": int(time.time() * 1000)}):
                raise ConnectionResetError("client disconnected")

        def on_result(outcome) -> None:
            with state:
                active.discard(outcome.spec.name)
                started = starts.pop(outcome.spec.name, time.monotonic())
            duration_ms = int((time.monotonic() - started) * 1000)
            print(f"[{verb}] done {outcome.spec.name} {outcome.kind} {duration_ms}ms", flush=True)
            emit(
                {
                    "type": "row",
                    "row": outcome_payload(outcome),
                    "durationMs": duration_ms,
                }
            )

        def heartbeat() -> None:
            while not stop.wait(2):
                with state:
                    running = sorted(active)
                elapsed_ms = int((time.monotonic() - started_at) * 1000)
                if not emit(
                    {
                        "type": "heartbeat",
                        "elapsedMs": elapsed_ms,
                        "running": running,
                        "at": int(time.time() * 1000),
                    }
                ):
                    return

        emit(
            {
                "type": "start",
                "verb": verb,
                "total": len(names),
                "names": list(names),
                "startedAt": int(time.time() * 1000),
            }
        )
        print(f"[{verb}] start total={len(names)}", flush=True)
        beat = threading.Thread(target=heartbeat, name=f"workbench-{verb}-heartbeat", daemon=True)
        beat.start()
        try:
            results = runner(on_start, on_result, token)
            emit({"type": "done", "summary": summary_payload(results)})
            print(f"[{verb}] finished in {int((time.monotonic() - started_at) * 1000)}ms", flush=True)
        except ConfigError as exc:
            print(f"[{verb}] failed: {exc}", flush=True)
            emit({"type": "error", "message": str(exc)})
        except Exception as exc:
            print(f"[{verb}] failed: {exc}", flush=True)
            emit({"type": "error", "message": str(exc)})
        finally:
            stop.set()
            beat.join(timeout=2)
            OPERATIONS.clear_current(token)
            OPERATIONS.release()

    def _pick_directory(self) -> None:
        try:
            directory = pick_directory(self.db_path)
        except ConfigError as exc:
            status = 409 if str(exc) == "Folder picker already open" else 400
            self._json({"message": str(exc), "code": getattr(exc, "code", "")}, status=status)
            return
        if directory is None:
            self._json({"cancelled": True})
            return
        try:
            payload = maintenance_payload(self.db_path)
        except ConfigError as exc:
            self._json({"message": str(exc)}, status=400)
            return
        payload["directoryId"] = directory.id
        self._json({"configPath": str(self.db_path), **payload})

    def _mutate(self, editor) -> None:
        if not OPERATIONS.acquire():
            self._json({"message": "Status or sync in progress; wait for it to finish before editing the catalog"}, status=409)
            return
        try:
            result = editor()
            payload = maintenance_payload(self.db_path)
        except ConfigError as exc:
            self._json({"message": str(exc)}, status=400)
            return
        else:
            if isinstance(result, Directory):
                payload["directoryId"] = result.id
            self._json({"configPath": str(self.db_path), **payload})
        finally:
            OPERATIONS.release()

    def _directory_id(self, text: str) -> int | None:
        if not text.isdigit():
            self._json({"message": "Invalid directory id"}, status=400)
            return None
        return int(text)

    def _repo_id(self, text: str) -> int | None:
        if not text.isdigit():
            self._json({"message": "Invalid repository id"}, status=400)
            return None
        return int(text)

    def _available(self, directory_id: int) -> None:
        try:
            payload = available_repos(self.db_path, directory_id)
        except ConfigError as exc:
            self._json({"message": str(exc)}, status=400)
            return
        self._json(payload)

    def _branches(self, directory_id: int, repo: str) -> None:
        if not repo or "/" in repo:
            self._json({"message": "Invalid repository name"}, status=400)
            return
        try:
            payload = branch_choices(self.db_path, directory_id, repo)
        except ConfigError as exc:
            self._json({"message": str(exc)}, status=400)
            return
        self._json(payload)

    def _read_repos(self) -> None:
        try:
            payload = maintenance_payload(self.db_path)
        except ConfigError as exc:
            self._json({"message": str(exc)}, status=400)
            return
        except OSError as exc:
            self._json({"message": str(exc)}, status=400)
            return
        self._json({"configPath": str(self.db_path), **payload})

    def _split(self) -> tuple[str, dict[str, list[str]]]:
        parsed = urlparse(self.path)
        return parsed.path, parse_qs(parsed.query)

    def _body(self) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        if length > 1_000_000:
            raise ValueError("Request body too large")
        raw = self.rfile.read(length) if length else b""
        if not raw:
            return {}
        try:
            data = json.loads(raw.decode("utf-8"))
        except json.JSONDecodeError as exc:
            raise ValueError("Request body is not valid JSON") from exc
        if not isinstance(data, dict):
            raise ValueError("Request body must be a JSON object")
        return data

    def _json(self, payload: dict, status: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _stream(self, produce) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "close")
        self.end_headers()

        write_lock = threading.Lock()

        def send(payload: dict) -> None:
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            with write_lock:
                self.wfile.write(b"data: " + data + b"\n\n")
                self.wfile.flush()

        try:
            produce(send)
        except (BrokenPipeError, ConnectionResetError):
            return

    def _static(self, path: str) -> None:
        relative = "index.html" if path in {"", "/"} else path.lstrip("/")
        candidate = (WEB_ROOT / relative).resolve()
        try:
            candidate.relative_to(WEB_ROOT.resolve())
        except ValueError:
            self.send_error(404)
            return
        if not candidate.is_file():
            self.send_error(404)
            return
        content = candidate.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", MIME.get(candidate.suffix, "application/octet-stream"))
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(content)

    def log_message(self, fmt: str, *args) -> None:
        print(f"[workbench] {self.address_string()} {fmt % args}", flush=True)


def serve(host: str, port: int, db_path: Path) -> None:
    adopt_legacy_db(db_path)
    if host not in {"127.0.0.1", "localhost", "::1"}:
        raise SystemExit("Rocky Workbench binds to localhost only")
    WorkbenchHandler.db_path = db_path.resolve()
    try:
        server = ThreadingHTTPServer((host, port), WorkbenchHandler)
    except OSError as exc:
        raise SystemExit(f"Could not start on {host}:{port}: {exc}") from exc
    url = f"http://{host}:{port}/"
    print(f"Rocky Workbench listening at {url}", flush=True)
    print("Press Ctrl+C to stop", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped", flush=True)
    finally:
        server.server_close()


if __name__ == "__main__":
    serve("127.0.0.1", 8765, default_db_path())