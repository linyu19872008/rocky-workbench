"""Certificate expiry checks through the openssl CLI."""

from __future__ import annotations

import shutil
import subprocess
import time

from workbench.doctor.checks.common import timeout_for
from workbench.doctor.manifest import DirectoryConfig
from workbench.doctor.models import CheckResult


def check_certificates(
    configs: tuple[tuple[DirectoryConfig, int], ...],
    deadline: float,
) -> list[CheckResult]:
    entries: list[tuple[DirectoryConfig, int]] = [
        (config, directory_id) for config, directory_id in configs if config.certificates
    ]
    if not entries:
        return [
            CheckResult(
                id="cert.none",
                category="certificates",
                severity="skip",
                title="Certificates",
                detail="no certificates configured",
            )
        ]
    openssl = shutil.which("openssl")
    if openssl is None:
        return [
            CheckResult(
                id="cert.openssl",
                category="certificates",
                severity="skip",
                title="Certificates",
                detail="openssl is not installed; certificate expiry was not checked",
                fix="Install openssl to enable certificate checks",
            )
        ]

    results: list[CheckResult] = []
    for config, directory_id in entries:
        for certificate in config.certificates:
            started = time.monotonic()
            path = certificate.path
            if not path.is_file():
                results.append(
                    CheckResult(
                        id=f"cert.{directory_id}.{path.name}",
                        category="certificates",
                        severity="fail",
                        title=path.name,
                        detail=f"certificate not found: {path}",
                        fix="Fix the manifest path or generate the certificate",
                        duration_ms=int((time.monotonic() - started) * 1000),
                    )
                )
                continue
            expired = _checkend(openssl, path, 0, deadline)
            soon = _checkend(openssl, path, certificate.warn_days * 86400, deadline)
            if expired is None or soon is None:
                severity = "warn"
                detail = "could not read certificate expiry"
                fix = "Check the certificate file and openssl output"
            elif expired is True:
                severity = "fail"
                detail = "certificate has expired"
                fix = "Renew the certificate"
            elif soon is True:
                severity = "warn"
                detail = f"certificate expires within {certificate.warn_days} days"
                fix = "Renew the certificate soon"
            else:
                severity = "pass"
                detail = f"certificate is valid for at least {certificate.warn_days} days"
                fix = ""
            results.append(
                CheckResult(
                    id=f"cert.{directory_id}.{path.name}",
                    category="certificates",
                    severity=severity,
                    title=path.name,
                    detail=detail,
                    fix=fix,
                    duration_ms=int((time.monotonic() - started) * 1000),
                )
            )
    return results


def _checkend(openssl: str, path, seconds: int, deadline: float) -> bool | None:
    try:
        result = subprocess.run(
            [openssl, "x509", "-checkend", str(seconds), "-noout", "-in", str(path)],
            capture_output=True,
            text=True,
            errors="replace",
            check=False,
            timeout=timeout_for(deadline, 5),
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode == 0:
        return False
    if result.returncode == 1:
        return True
    return None
