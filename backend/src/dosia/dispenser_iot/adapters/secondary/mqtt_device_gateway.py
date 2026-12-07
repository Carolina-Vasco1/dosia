"""Driven adapter: publica comandos hacia el dispensador / gemelo digital vía MQTT."""
from __future__ import annotations

import json
import logging

from dosia.dispenser_iot.application.ports import ScheduledItem
from dosia.shared_kernel.types import iso

log = logging.getLogger("dosia.mqtt")


class MqttDeviceGateway:
    def __init__(self, client) -> None:
        self._client = client  # paho.mqtt.client.Client ya conectado

    def publish_schedule(self, dispenser_id: str, items: list[ScheduledItem]) -> None:
        body = {"items": [{"occurrence_id": i.occurrence_id, "scheduled_at": iso(i.scheduled_at),
                           "medication": i.medication_name, "dose": i.dose_label} for i in items]}
        self._client.publish(f"dosia/v1/{dispenser_id}/cmd/schedule", json.dumps(body), qos=1, retain=True)

    def request_resend(self, dispenser_id: str, missing_seqs: list[int]) -> None:
        self._client.publish(f"dosia/v1/{dispenser_id}/cmd/resend",
                             json.dumps({"seqs": missing_seqs}), qos=1)


class NullDeviceGateway:
    """Cuando no hay broker configurado (desarrollo/tests)."""

    def __init__(self) -> None:
        self.schedules: dict[str, list[ScheduledItem]] = {}
        self.resends: list[tuple[str, list[int]]] = []

    def publish_schedule(self, dispenser_id: str, items: list[ScheduledItem]) -> None:
        self.schedules[dispenser_id] = items

    def request_resend(self, dispenser_id: str, missing_seqs: list[int]) -> None:
        self.resends.append((dispenser_id, missing_seqs))
        log.info("resend solicitado a %s: %s", dispenser_id, missing_seqs)
