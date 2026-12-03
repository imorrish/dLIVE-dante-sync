from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


class ConfigError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class SourceConfig:
    kind: str
    path: Path | None = None
    command: tuple[str, ...] = ()
    timeout_seconds: float = 10.0


@dataclass(frozen=True, slots=True)
class BackendConfig:
    kind: str
    device: str
    state_path: Path | None = None
    list_command: tuple[str, ...] = ()
    set_command: tuple[str, ...] = ()
    timeout_seconds: float = 10.0
    rollback_on_error: bool = True


@dataclass(frozen=True, slots=True)
class MappingConfig:
    mode: str = "identity"
    channels: int = 64
    path: Path | None = None


@dataclass(frozen=True, slots=True)
class LabelConfig:
    max_length: int = 31
    ascii_only: bool = True
    space_replacement: str = "_"
    allowed_pattern: str = r"[^A-Za-z0-9_-]+"
    empty_policy: str = "keep"
    fallback_format: str = "CH{source_channel:02d}"
    deduplicate: bool = True


@dataclass(frozen=True, slots=True)
class AppConfig:
    source: SourceConfig
    backend: BackendConfig
    mapping: MappingConfig = field(default_factory=MappingConfig)
    labels: LabelConfig = field(default_factory=LabelConfig)
    config_path: Path = Path("config.toml")


def _resolve(base: Path, value: Any) -> Path | None:
    if value in (None, ""):
        return None
    path = Path(str(value)).expanduser()
    return path if path.is_absolute() else (base / path).resolve()


def _command(section: dict[str, Any], key: str) -> tuple[str, ...]:
    value = section.get(key, [])
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise ConfigError(f"{key} must be an array of strings")
    return tuple(value)


def load_config(path: str | Path) -> AppConfig:
    config_path = Path(path).expanduser().resolve()
    try:
        data = tomllib.loads(config_path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ConfigError(f"Configuration file not found: {config_path}") from exc
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"Invalid TOML in {config_path}: {exc}") from exc

    base = config_path.parent
    source_data = data.get("source", {})
    backend_data = data.get("backend", {})
    mapping_data = data.get("mapping", {})
    label_data = data.get("labels", {})

    source = SourceConfig(
        kind=str(source_data.get("kind", "csv")),
        path=_resolve(base, source_data.get("path")),
        command=_command(source_data, "command"),
        timeout_seconds=float(source_data.get("timeout_seconds", 10)),
    )
    backend = BackendConfig(
        kind=str(backend_data.get("kind", "statefile")),
        device=str(backend_data.get("device", "")).strip(),
        state_path=_resolve(base, backend_data.get("state_path")),
        list_command=_command(backend_data, "list_command"),
        set_command=_command(backend_data, "set_command"),
        timeout_seconds=float(backend_data.get("timeout_seconds", 10)),
        rollback_on_error=bool(backend_data.get("rollback_on_error", True)),
    )
    mapping = MappingConfig(
        mode=str(mapping_data.get("mode", "identity")),
        channels=int(mapping_data.get("channels", 64)),
        path=_resolve(base, mapping_data.get("path")),
    )
    labels = LabelConfig(
        max_length=int(label_data.get("max_length", 31)),
        ascii_only=bool(label_data.get("ascii_only", True)),
        space_replacement=str(label_data.get("space_replacement", "_")),
        allowed_pattern=str(label_data.get("allowed_pattern", r"[^A-Za-z0-9_-]+")),
        empty_policy=str(label_data.get("empty_policy", "keep")),
        fallback_format=str(label_data.get("fallback_format", "CH{source_channel:02d}")),
        deduplicate=bool(label_data.get("deduplicate", True)),
    )

    if source.kind not in {"csv", "command"}:
        raise ConfigError("source.kind must be 'csv' or 'command'")
    if source.kind == "csv" and source.path is None:
        raise ConfigError("source.path is required for a CSV source")
    if source.kind == "command" and not source.command:
        raise ConfigError("source.command is required for a command source")
    if backend.kind not in {"statefile", "command"}:
        raise ConfigError("backend.kind must be 'statefile' or 'command'")
    if not backend.device:
        raise ConfigError("backend.device is required")
    if backend.kind == "statefile" and backend.state_path is None:
        raise ConfigError("backend.state_path is required for a statefile backend")
    if backend.kind == "command" and (not backend.list_command or not backend.set_command):
        raise ConfigError("backend.list_command and backend.set_command are required")
    if mapping.mode not in {"identity", "csv"}:
        raise ConfigError("mapping.mode must be 'identity' or 'csv'")
    if mapping.mode == "csv" and mapping.path is None:
        raise ConfigError("mapping.path is required when mapping.mode is 'csv'")
    if not 1 <= mapping.channels <= 64:
        raise ConfigError("mapping.channels must be between 1 and 64 for M-DANTE")
    if not 1 <= labels.max_length <= 128:
        raise ConfigError("labels.max_length must be between 1 and 128")
    if labels.empty_policy not in {"keep", "clear", "fallback"}:
        raise ConfigError("labels.empty_policy must be keep, clear, or fallback")
    if len(labels.space_replacement) > 1:
        raise ConfigError("labels.space_replacement must contain zero or one character")

    return AppConfig(source, backend, mapping, labels, config_path)
