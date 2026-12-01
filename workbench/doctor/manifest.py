"""Load the single workspace doctor manifest."""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from workbench.repos.config_file import source_checkout, user_data_dir

MANIFEST_NAME = "rocky-workbench.toml"
TOOL_RE = re.compile(r"^([A-Za-z0-9._+-]+)(?:>=(\d+(?:\.\d+)*))?$")


@dataclass(frozen=True)
class ManifestIssue:
    severity: str
    message: str


@dataclass(frozen=True)
class ToolRequirement:
    name: str
    minimum: tuple[int, ...] | None = None


@dataclass(frozen=True)
class PortRequirement:
    name: str
    host: str
    port: int
    required: bool = True
    health: str = ""


@dataclass(frozen=True)
class CertificateRequirement:
    path: Path
    warn_days: int = 30


@dataclass(frozen=True)
class DirectoryConfig:
    path: Path
    required_env: tuple[str, ...] = ()
    optional_env: tuple[str, ...] = ()
    ports: tuple[PortRequirement, ...] = ()
    certificates: tuple[CertificateRequirement, ...] = ()


@dataclass
class Manifest:
    path: Path
    exists: bool = False
    version: int = 1
    required_tools: tuple[ToolRequirement, ...] = ()
    min_free_gb: float = 1.0
    warn_free_gb: float = 2.0
    network: bool = False
    directories: tuple[DirectoryConfig, ...] = ()
    issues: list[ManifestIssue] = field(default_factory=list)


def default_manifest_path() -> Path:
    checkout = source_checkout()
    base = checkout / "data" if checkout is not None else user_data_dir()
    return base / MANIFEST_NAME


def load_manifest(path: Path | None = None) -> Manifest:
    chosen = Path(path).expanduser() if path is not None else default_manifest_path()
    if not chosen.is_file():
        return Manifest(path=chosen, exists=False)
    try:
        raw = tomllib.loads(chosen.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as exc:
        return Manifest(
            path=chosen,
            exists=True,
            issues=[ManifestIssue("fail", f"TOML parse error: {exc}")],
        )
    except OSError as exc:
        return Manifest(
            path=chosen,
            exists=True,
            issues=[ManifestIssue("fail", f"Could not read manifest: {exc}")],
        )
    return _parse(chosen, raw)


def _parse(path: Path, raw: dict) -> Manifest:
    manifest = Manifest(path=path, exists=True)
    issues = manifest.issues
    version = raw.get("version")
    if version != 1:
        issues.append(ManifestIssue("fail", "version must be 1"))
    for key in sorted(set(raw) - {"version", "doctor", "directory"}):
        issues.append(ManifestIssue("warn", f"unknown top-level key: {key}"))
    doctor = raw.get("doctor", {})
    if not isinstance(doctor, dict):
        issues.append(ManifestIssue("fail", "doctor must be a table"))
        doctor = {}

    tools: list[ToolRequirement] = []
    raw_tools = doctor.get("required_tools", [])
    if not isinstance(raw_tools, list):
        issues.append(ManifestIssue("fail", "doctor.required_tools must be a list"))
    else:
        seen: set[str] = set()
        for item in raw_tools:
            parsed = _parse_tool(item)
            if parsed is None:
                issues.append(ManifestIssue("fail", f"invalid tool requirement: {item!r}"))
                continue
            if parsed.name in seen:
                issues.append(ManifestIssue("warn", f"duplicate tool requirement: {parsed.name}"))
                continue
            seen.add(parsed.name)
            tools.append(parsed)

    min_free = _positive_float(doctor.get("min_free_gb", 1.0), "doctor.min_free_gb", issues)
    warn_default = min_free * 1.5 if min_free else 0.0
    warn_free = _positive_float(doctor.get("warn_free_gb", warn_default), "doctor.warn_free_gb", issues)
    if warn_free < min_free:
        issues.append(ManifestIssue("warn", "doctor.warn_free_gb is below min_free_gb"))
        warn_free = min_free
    network = doctor.get("network", False)
    if not isinstance(network, bool):
        issues.append(ManifestIssue("warn", "doctor.network must be a boolean"))
        network = False

    raw_directories = raw.get("directory", [])
    if not isinstance(raw_directories, list):
        issues.append(ManifestIssue("fail", "directory must be an array of tables"))
        raw_directories = []
    directories: list[DirectoryConfig] = []
    seen_paths: set[Path] = set()
    for index, item in enumerate(raw_directories, 1):
        parsed = _parse_directory(item, index, issues)
        if parsed is None:
            continue
        if parsed.path in seen_paths:
            issues.append(ManifestIssue("fail", f"duplicate directory path: {parsed.path}"))
            continue
        seen_paths.add(parsed.path)
        directories.append(parsed)

    manifest.version = 1
    manifest.required_tools = tuple(tools)
    manifest.min_free_gb = min_free
    manifest.warn_free_gb = warn_free
    manifest.network = network
    manifest.directories = tuple(directories)
    return manifest


def _parse_tool(item: object) -> ToolRequirement | None:
    if not isinstance(item, str):
        return None
    match = TOOL_RE.fullmatch(item.strip())
    if match is None:
        return None
    minimum = None
    if match.group(2):
        minimum = tuple(int(part) for part in match.group(2).split("."))
    return ToolRequirement(match.group(1), minimum)


def _positive_float(value: object, name: str, issues: list[ManifestIssue]) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
        issues.append(ManifestIssue("fail", f"{name} must be a non-negative number"))
        return 0.0
    return float(value)


def _parse_directory(item: object, index: int, issues: list[ManifestIssue]) -> DirectoryConfig | None:
    if not isinstance(item, dict):
        issues.append(ManifestIssue("fail", f"directory[{index}] must be a table"))
        return None
    raw_path = item.get("path")
    if not isinstance(raw_path, str) or not raw_path.strip():
        issues.append(ManifestIssue("fail", f"directory[{index}].path is required"))
        return None
    base = source_checkout() or Path.cwd()
    directory_path = Path(raw_path).expanduser()
    if not directory_path.is_absolute():
        directory_path = base / directory_path
    directory_path = directory_path.resolve()

    required_env = _string_list(item.get("required_env", []), f"directory[{index}].required_env", issues)
    optional_env = _string_list(item.get("optional_env", []), f"directory[{index}].optional_env", issues)
    ports = _parse_ports(item.get("ports", []), index, issues)
    certificates = _parse_certificates(item.get("certificates", []), index, directory_path, issues)
    return DirectoryConfig(directory_path, required_env, optional_env, ports, certificates)


def _string_list(value: object, name: str, issues: list[ManifestIssue]) -> tuple[str, ...]:
    if not isinstance(value, list) or not all(isinstance(item, str) and item for item in value):
        issues.append(ManifestIssue("fail", f"{name} must be a list of non-empty strings"))
        return ()
    return tuple(value)


def _parse_ports(value: object, index: int, issues: list[ManifestIssue]) -> tuple[PortRequirement, ...]:
    if not isinstance(value, list):
        issues.append(ManifestIssue("fail", f"directory[{index}].ports must be an array"))
        return ()
    ports: list[PortRequirement] = []
    seen: set[str] = set()
    for port_index, item in enumerate(value, 1):
        if not isinstance(item, dict):
            issues.append(ManifestIssue("fail", f"directory[{index}].ports[{port_index}] must be a table"))
            continue
        name = item.get("name")
        port = item.get("port")
        if not isinstance(name, str) or not name or name in seen:
            issues.append(ManifestIssue("fail", f"directory[{index}].ports[{port_index}].name is invalid"))
            continue
        if not isinstance(port, int) or isinstance(port, bool) or not 1 <= port <= 65535:
            issues.append(ManifestIssue("fail", f"directory[{index}].ports[{port_index}].port is invalid"))
            continue
        host = item.get("host", "127.0.0.1")
        required = item.get("required", True)
        health = item.get("health", "")
        if not isinstance(host, str) or not host:
            issues.append(ManifestIssue("warn", f"directory[{index}].ports[{port_index}].host is invalid"))
            host = "127.0.0.1"
        if not isinstance(required, bool):
            issues.append(ManifestIssue("warn", f"directory[{index}].ports[{port_index}].required must be boolean"))
            required = True
        if not isinstance(health, str):
            issues.append(ManifestIssue("warn", f"directory[{index}].ports[{port_index}].health must be a string"))
            health = ""
        seen.add(name)
        ports.append(PortRequirement(name, host, port, required, health))
    return tuple(ports)


def _parse_certificates(
    value: object, index: int, directory: Path, issues: list[ManifestIssue]
) -> tuple[CertificateRequirement, ...]:
    if not isinstance(value, list):
        issues.append(ManifestIssue("fail", f"directory[{index}].certificates must be an array"))
        return ()
    certificates: list[CertificateRequirement] = []
    for cert_index, item in enumerate(value, 1):
        if not isinstance(item, dict) or not isinstance(item.get("path"), str):
            issues.append(ManifestIssue("fail", f"directory[{index}].certificates[{cert_index}].path is required"))
            continue
        candidate = Path(item["path"]).expanduser()
        if not candidate.is_absolute():
            candidate = directory / candidate
        candidate = candidate.resolve()
        try:
            candidate.relative_to(directory)
        except ValueError:
            issues.append(ManifestIssue("fail", f"directory[{index}].certificates[{cert_index}] escapes the directory"))
            continue
        warn_days = item.get("warn_days", 30)
        if not isinstance(warn_days, int) or isinstance(warn_days, bool) or warn_days < 0:
            issues.append(ManifestIssue("warn", f"directory[{index}].certificates[{cert_index}].warn_days is invalid"))
            warn_days = 30
        certificates.append(CertificateRequirement(candidate, warn_days))
    return tuple(certificates)


def detected_tools(directory: Path) -> tuple[str, ...]:
    names: list[str] = []
    if (directory / "package.json").is_file():
        names.append("node")
    if (directory / "pnpm-lock.yaml").is_file():
        names.append("pnpm")
    if (directory / "pyproject.toml").is_file() or (directory / "requirements.txt").is_file():
        names.append("python")
    compose = directory / "compose.yml"
    if (directory / "Dockerfile").is_file() or compose.is_file() or (directory / "compose.yaml").is_file():
        names.append("docker")
    return tuple(dict.fromkeys(names))
