from __future__ import annotations

import csv
import re
import unicodedata
from pathlib import Path

from .config import LabelConfig, MappingConfig
from .io_adapters import AdapterError
from .models import Change, MappingEntry, SyncPlan


def load_mapping(config: MappingConfig) -> list[MappingEntry]:
    if config.mode == "identity":
        return [MappingEntry(channel, channel) for channel in range(1, config.channels + 1)]

    assert config.path is not None
    try:
        with config.path.open(newline="", encoding="utf-8-sig") as stream:
            rows = csv.DictReader(stream)
            if not rows.fieldnames or not {"dante_tx", "source_channel"}.issubset(rows.fieldnames):
                raise AdapterError("Mapping CSV requires dante_tx,source_channel headers")
            mapping: list[MappingEntry] = []
            seen: set[int] = set()
            for row in rows:
                dante_tx = int(row["dante_tx"])
                source_channel = int(row["source_channel"])
                if not 1 <= dante_tx <= config.channels:
                    raise AdapterError(
                        f"Dante TX {dante_tx} is outside configured range 1-{config.channels}"
                    )
                if source_channel < 1:
                    raise AdapterError("Source channels must be positive")
                if dante_tx in seen:
                    raise AdapterError(f"Duplicate Dante TX {dante_tx} in mapping")
                seen.add(dante_tx)
                mapping.append(MappingEntry(dante_tx, source_channel))
            return sorted(mapping, key=lambda entry: entry.dante_tx)
    except (OSError, ValueError) as exc:
        if isinstance(exc, AdapterError):
            raise
        raise AdapterError(f"Could not read mapping CSV {config.path}: {exc}") from exc


def normalize_label(label: str, source_channel: int, config: LabelConfig) -> str | None:
    value = unicodedata.normalize("NFKC", label).strip()
    if not value:
        if config.empty_policy == "keep":
            return None
        if config.empty_policy == "fallback":
            value = config.fallback_format.format(source_channel=source_channel)
    if config.ascii_only:
        value = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")
    if config.space_replacement:
        value = re.sub(r"\s+", config.space_replacement, value)
    else:
        value = re.sub(r"\s+", "", value)
    value = re.sub(config.allowed_pattern, "", value)
    if config.space_replacement:
        separator = re.escape(config.space_replacement)
        value = re.sub(f"{separator}+", config.space_replacement, value)
        value = value.strip(config.space_replacement)
    value = value[: config.max_length]
    if not value and config.empty_policy == "keep":
        return None
    if not value and config.empty_policy == "fallback":
        value = config.fallback_format.format(source_channel=source_channel)[: config.max_length]
    return value


def _deduplicate(desired: list[tuple[MappingEntry, str]], max_length: int) -> list[tuple[MappingEntry, str]]:
    counts: dict[str, int] = {}
    result: list[tuple[MappingEntry, str]] = []
    for entry, label in desired:
        key = label.casefold()
        counts[key] = counts.get(key, 0) + 1
        if counts[key] == 1 or not label:
            result.append((entry, label))
            continue
        suffix = f"_{counts[key]}"
        candidate = f"{label[: max(0, max_length - len(suffix))]}{suffix}"
        while candidate.casefold() in {item[1].casefold() for item in result}:
            counts[key] += 1
            suffix = f"_{counts[key]}"
            candidate = f"{label[: max(0, max_length - len(suffix))]}{suffix}"
        result.append((entry, candidate))
    return result


def build_plan(
    device: str,
    source: dict[int, str],
    current: dict[int, str],
    mapping: list[MappingEntry],
    label_config: LabelConfig,
) -> SyncPlan:
    plan = SyncPlan(device=device)
    desired: list[tuple[MappingEntry, str]] = []

    for entry in mapping:
        if entry.source_channel not in source:
            plan.warnings.append(
                f"Dante TX {entry.dante_tx}: source channel {entry.source_channel} is missing"
            )
            plan.kept += 1
            continue
        normalized = normalize_label(source[entry.source_channel], entry.source_channel, label_config)
        if normalized is None:
            plan.kept += 1
            continue
        desired.append((entry, normalized))

    if label_config.deduplicate:
        desired = _deduplicate(desired, label_config.max_length)

    for entry, label in desired:
        existing = current.get(entry.dante_tx, "")
        if existing == label:
            plan.unchanged += 1
        else:
            plan.changes.append(
                Change(entry.dante_tx, entry.source_channel, existing, label)
            )
    return plan
