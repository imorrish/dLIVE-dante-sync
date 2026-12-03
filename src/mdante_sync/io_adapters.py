from __future__ import annotations

import csv
import json
import os
import subprocess
import tempfile
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Iterable

from .config import AppConfig, BackendConfig, ConfigError, SourceConfig
from .models import ChannelLabel


class AdapterError(RuntimeError):
    pass


def _run(command: Iterable[str], timeout: float) -> str:
    args = list(command)
    try:
        completed = subprocess.run(
            args,
            check=True,
            capture_output=True,
            text=True,
            timeout=timeout,
            shell=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        detail = getattr(exc, "stderr", "") or str(exc)
        raise AdapterError(f"Command failed: {args!r}: {detail.strip()}") from exc
    return completed.stdout


def _parse_channel_rows(payload: Any, envelope: str) -> dict[int, str]:
    if isinstance(payload, dict) and envelope in payload:
        payload = payload[envelope]
    if isinstance(payload, dict):
        try:
            return {int(channel): str(label) for channel, label in payload.items()}
        except (TypeError, ValueError) as exc:
            raise AdapterError(f"Invalid {envelope} mapping") from exc
    if isinstance(payload, list):
        result: dict[int, str] = {}
        for row in payload:
            if not isinstance(row, dict) or "channel" not in row or "label" not in row:
                raise AdapterError(f"Each {envelope} row needs channel and label")
            channel = int(row["channel"])
            if channel in result:
                raise AdapterError(f"Duplicate channel {channel} in {envelope} output")
            result[channel] = str(row["label"])
        return result
    raise AdapterError(f"Expected an object or array for {envelope}")


def load_source(config: SourceConfig) -> dict[int, str]:
    if config.kind == "csv":
        assert config.path is not None
        try:
            with config.path.open(newline="", encoding="utf-8-sig") as stream:
                rows = csv.DictReader(stream)
                if not rows.fieldnames or not {"channel", "label"}.issubset(rows.fieldnames):
                    raise AdapterError("Source CSV requires channel,label headers")
                result: dict[int, str] = {}
                for row in rows:
                    channel = int(row["channel"])
                    if channel < 1:
                        raise AdapterError("Source channels must be positive")
                    if channel in result:
                        raise AdapterError(f"Duplicate source channel {channel}")
                    result[channel] = row["label"] or ""
                return result
        except (OSError, ValueError) as exc:
            if isinstance(exc, AdapterError):
                raise
            raise AdapterError(f"Could not read source CSV {config.path}: {exc}") from exc

    output = _run(config.command, config.timeout_seconds)
    try:
        payload = json.loads(output)
    except json.JSONDecodeError as exc:
        raise AdapterError(f"Source command did not return valid JSON: {exc}") from exc
    return _parse_channel_rows(payload, "channels")


class DanteBackend(ABC):
    def __init__(self, config: BackendConfig):
        self.config = config

    @abstractmethod
    def get_tx_labels(self) -> dict[int, str]:
        raise NotImplementedError

    @abstractmethod
    def set_tx_label(self, channel: int, label: str) -> None:
        raise NotImplementedError


class StateFileBackend(DanteBackend):
    @property
    def path(self) -> Path:
        assert self.config.state_path is not None
        return self.config.state_path

    def _read(self) -> dict[str, Any]:
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise AdapterError(f"Could not read state file {self.path}: {exc}") from exc
        if payload.get("device") != self.config.device:
            raise AdapterError(
                f"State file device {payload.get('device')!r} does not match "
                f"configured device {self.config.device!r}"
            )
        return payload

    def get_tx_labels(self) -> dict[int, str]:
        return _parse_channel_rows(self._read(), "tx")

    def set_tx_label(self, channel: int, label: str) -> None:
        payload = self._read()
        tx = payload.setdefault("tx", {})
        if isinstance(tx, list):
            tx = {str(row["channel"]): str(row["label"]) for row in tx}
            payload["tx"] = tx
        tx[str(channel)] = label
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, temporary = tempfile.mkstemp(prefix=self.path.name, dir=self.path.parent, text=True)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump(payload, stream, indent=2, sort_keys=True)
                stream.write("\n")
            os.replace(temporary, self.path)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)


class _SafeFormat(dict[str, object]):
    def __missing__(self, key: str) -> object:
        raise AdapterError(f"Unknown command template placeholder: {{{key}}}")


class CommandBackend(DanteBackend):
    def _expand(self, template: tuple[str, ...], **values: object) -> list[str]:
        allowed = _SafeFormat(device=self.config.device, **values)
        return [token.format_map(allowed) for token in template]

    def get_tx_labels(self) -> dict[int, str]:
        command = self._expand(self.config.list_command)
        output = _run(command, self.config.timeout_seconds)
        try:
            payload = json.loads(output)
        except json.JSONDecodeError as exc:
            raise AdapterError(f"Dante list command did not return valid JSON: {exc}") from exc
        if isinstance(payload, dict) and payload.get("device", self.config.device) != self.config.device:
            raise AdapterError("Dante list command returned a different device")
        return _parse_channel_rows(payload, "tx")

    def set_tx_label(self, channel: int, label: str) -> None:
        command = self._expand(self.config.set_command, channel=channel, label=label)
        _run(command, self.config.timeout_seconds)


def make_backend(config: AppConfig) -> DanteBackend:
    if config.backend.kind == "statefile":
        return StateFileBackend(config.backend)
    if config.backend.kind == "command":
        return CommandBackend(config.backend)
    raise ConfigError(f"Unsupported backend: {config.backend.kind}")
