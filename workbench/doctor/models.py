"""Result models shared by the doctor runner, CLI, and web API."""

from __future__ import annotations

from dataclasses import dataclass, field

SEVERITIES = ("pass", "warn", "fail", "skip")
CATEGORY_ORDER = (
    "config",
    "disk",
    "tools",
    "workspace",
    "environment",
    "services",
    "certificates",
    "network",
)


@dataclass(frozen=True)
class CheckResult:
    id: str
    category: str
    severity: str
    title: str
    detail: str = ""
    fix: str = ""
    duration_ms: int = 0

    def as_dict(self) -> dict:
        return {
            "id": self.id,
            "category": self.category,
            "severity": self.severity,
            "title": self.title,
            "detail": self.detail,
            "fix": self.fix,
            "duration_ms": self.duration_ms,
        }


@dataclass
class Report:
    checks: list[CheckResult] = field(default_factory=list)
    duration_ms: int = 0
    manifest_path: str = ""
    network: bool = False

    def summary(self) -> dict[str, int]:
        counts = {severity: 0 for severity in SEVERITIES}
        for check in self.checks:
            counts[check.severity] = counts.get(check.severity, 0) + 1
        return counts

    def has_failures(self) -> bool:
        return any(check.severity == "fail" for check in self.checks)

    def has_warnings(self) -> bool:
        return any(check.severity == "warn" for check in self.checks)

    def sorted_checks(self) -> list[CheckResult]:
        order = {name: index for index, name in enumerate(CATEGORY_ORDER)}
        return sorted(self.checks, key=lambda check: (order.get(check.category, len(order)), check.id))

    def as_dict(self) -> dict:
        return {
            "schema_version": 1,
            "duration_ms": self.duration_ms,
            "manifest_path": self.manifest_path,
            "network": self.network,
            "summary": self.summary(),
            "checks": [check.as_dict() for check in self.sorted_checks()],
        }
