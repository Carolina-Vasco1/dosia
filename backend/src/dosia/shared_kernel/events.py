from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Iterable, Protocol


@dataclass(frozen=True, kw_only=True)
class DomainEvent:
    occurred_at: datetime


class EventPublisher(Protocol):
    def publish(self, events: Iterable[DomainEvent]) -> None: ...
