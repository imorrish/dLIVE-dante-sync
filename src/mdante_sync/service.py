from __future__ import annotations

import json
import time
from dataclasses import asdict
from typing import TextIO

from .config import AppConfig
from .io_adapters import AdapterError, DanteBackend, load_source, make_backend
from .models import SyncPlan
from .planner import build_plan, load_mapping


def create_plan(config: AppConfig, backend: DanteBackend | None = None) -> tuple[SyncPlan, DanteBackend]:
    active_backend = backend or make_backend(config)
    source = load_source(config.source)
    current = active_backend.get_tx_labels()
    mapping = load_mapping(config.mapping)
    return (
        build_plan(config.backend.device, source, current, mapping, config.labels),
        active_backend,
    )


def apply_plan(config: AppConfig, plan: SyncPlan, backend: DanteBackend) -> None:
    completed = []
    try:
        for change in plan.changes:
            backend.set_tx_label(change.dante_tx, change.desired)
            completed.append(change)
    except Exception as exc:
        if config.backend.rollback_on_error:
            rollback_errors: list[str] = []
            for change in reversed(completed):
                try:
                    backend.set_tx_label(change.dante_tx, change.current)
                except Exception as rollback_exc:  # continue all rollback attempts
                    rollback_errors.append(f"TX {change.dante_tx}: {rollback_exc}")
            suffix = ""
            if rollback_errors:
                suffix = "; rollback failures: " + ", ".join(rollback_errors)
            raise AdapterError(f"Apply failed after {len(completed)} changes: {exc}{suffix}") from exc
        raise


def plan_as_dict(plan: SyncPlan) -> dict[str, object]:
    return {
        "device": plan.device,
        "changes": [asdict(change) for change in plan.changes],
        "unchanged": plan.unchanged,
        "kept": plan.kept,
        "warnings": plan.warnings,
    }


def render_plan(plan: SyncPlan, stream: TextIO) -> None:
    print(f"Device: {plan.device}", file=stream)
    print(
        f"Changes: {len(plan.changes)} | Unchanged: {plan.unchanged} | Kept: {plan.kept}",
        file=stream,
    )
    if plan.changes:
        print("", file=stream)
        print("TX   Source  Current                         Desired", file=stream)
        print("---  ------  ------------------------------  ------------------------------", file=stream)
        for change in plan.changes:
            print(
                f"{change.dante_tx:>3}  {change.source_channel:>6}  "
                f"{change.current[:30]:<30}  {change.desired[:30]}",
                file=stream,
            )
    for warning in plan.warnings:
        print(f"WARNING: {warning}", file=stream)
