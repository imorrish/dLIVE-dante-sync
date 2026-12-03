from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class ChannelLabel:
    channel: int
    label: str


@dataclass(frozen=True, slots=True)
class MappingEntry:
    dante_tx: int
    source_channel: int


@dataclass(frozen=True, slots=True)
class Change:
    dante_tx: int
    source_channel: int
    current: str
    desired: str


@dataclass(slots=True)
class SyncPlan:
    device: str
    changes: list[Change] = field(default_factory=list)
    unchanged: int = 0
    kept: int = 0
    warnings: list[str] = field(default_factory=list)
