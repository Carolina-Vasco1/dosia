from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from dosia.dispenser_iot.domain.model import Dispenser


class DispenserRepository(Protocol):
    def get(self, dispenser_id: str) -> Dispenser | None: ...
    def get_by_patient(self, patient_id: str) -> Dispenser | None: ...
    def save(self, dispenser: Dispenser) -> None: ...


@dataclass(frozen=True)
class ScheduledItem:
    occurrence_id: str
    scheduled_at: datetime
    medication_name: str
    dose_label: str


class DoseConfirmationPort(Protocol):
    """ACL de salida hacia Prescription. confirmation_id = event_id => idempotente."""

    def confirm(self, occurrence_id: str, confirmation_id: str, taken_at: datetime) -> None: ...


class PrescriptionReadPort(Protocol):
    def pending_today(self, patient_id: str) -> int: ...
    def upcoming(self, patient_id: str, hours: int = 72) -> list[ScheduledItem]: ...


class DeviceGatewayPort(Protocol):
    def publish_schedule(self, dispenser_id: str, items: list[ScheduledItem]) -> None: ...
    def request_resend(self, dispenser_id: str, missing_seqs: list[int]) -> None: ...
