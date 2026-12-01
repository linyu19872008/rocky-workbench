"""Configured TCP port and HTTP health checks."""

from __future__ import annotations

import socket
import time
import urllib.error
import urllib.request

from workbench.doctor.checks.common import timeout_for
from workbench.doctor.manifest import DirectoryConfig
from workbench.doctor.models import CheckResult


def _health_url(host: str, port: int, health: str) -> str:
    if health.startswith(("http://", "https://")):
        return health
    path = health if health.startswith("/") else f"/{health}"
    return f"http://{host}:{port}{path}"


def _check_one(name: str, host: str, port: int, required: bool, health: str, deadline: float) -> tuple[str, str]:
    timeout = timeout_for(deadline, 2)
    try:
        with socket.create_connection((host, port), timeout=timeout):
            pass
    except OSError as exc:
        severity = "fail" if required else "warn"
        return severity, f"not listening on {host}:{port} ({exc})"
    if not health:
        return "pass", f"listening on {host}:{port}"
    url = _health_url(host, port, health)
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            status = response.status
    except urllib.error.HTTPError as exc:
        severity = "fail" if required else "warn"
        return severity, f"listening, but {url} returned HTTP {exc.code}"
    except (urllib.error.URLError, OSError) as exc:
        severity = "fail" if required else "warn"
        return severity, f"listening, but {url} failed: {exc}"
    if 200 <= status < 400:
        return "pass", f"listening; {url} returned {status}"
    severity = "fail" if required else "warn"
    return severity, f"listening; {url} returned {status}"


def check_ports(configs: tuple[tuple[DirectoryConfig, int], ...], deadline: float) -> list[CheckResult]:
    results: list[CheckResult] = []
    for config, directory_id in configs:
        for port in config.ports:
            started = time.monotonic()
            severity, detail = _check_one(
                port.name, port.host, port.port, port.required, port.health, deadline
            )
            results.append(
                CheckResult(
                    id=f"port.{directory_id}.{port.name}",
                    category="services",
                    severity=severity,
                    title=f"{port.name} ({port.host}:{port.port})",
                    detail=detail,
                    fix="Start the service or free the port" if severity != "pass" else "",
                    duration_ms=int((time.monotonic() - started) * 1000),
                )
            )
    if not results:
        results.append(
            CheckResult(
                id="port.none",
                category="services",
                severity="skip",
                title="Ports",
                detail="no ports configured",
            )
        )
    return results
