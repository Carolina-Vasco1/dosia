from __future__ import annotations

import logging
from collections import defaultdict
from typing import Callable, Iterable

from dosia.shared_kernel.events import DomainEvent

log = logging.getLogger("dosia.events")


class InMemoryEventBus:
    """EventPublisher síncrono en proceso. En producción: outbox transaccional + worker."""

    def __init__(self) -> None:
        self._handlers: dict[type, list[Callable]] = defaultdict(list)
        self.published: list[DomainEvent] = []

    def subscribe(self, event_type: type, handler: Callable) -> None:
        self._handlers[event_type].append(handler)

    def publish(self, events: Iterable[DomainEvent]) -> None:
        for event in events:
            self.published.append(event)
            for handler in self._handlers.get(type(event), []):
                try:
                    handler(event)
                except Exception:  # noqa: BLE001 - un suscriptor roto no debe romper el caso de uso
                    log.exception("Fallo en suscriptor de %s", type(event).__name__)
