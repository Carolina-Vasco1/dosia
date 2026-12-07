from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum

from dosia.shared_kernel.events import DomainEvent

from .errors import InvalidTransition
from .events import DoseConfirmationMerged, DoseConfirmed, DoseMissed
from .policies import ConfirmationWindowPolicy, ConflictResolutionPolicy, MissedDosePolicy
from .value_objects import DoseOccurrenceId, IntakeSource, IntakeWindow


class OccurrenceStatus(str, Enum):
    SCHEDULED = "SCHEDULED"
    TAKEN = "TAKEN"
    MISSED = "MISSED"
    CANCELLED = "CANCELLED"


class ConfirmOutcome(str, Enum):
    CONFIRMED = "CONFIRMED"   # primera confirmación
    MERGED = "MERGED"         # otra fuente confirmó una toma ya TAKEN
    DUPLICATE = "DUPLICATE"   # mismo confirmation_id reenviado: no-op


@dataclass(frozen=True)
class Confirmation:
    confirmation_id: str
    source: IntakeSource
    taken_at: datetime


class DoseOccurrence:
    """Aggregate Root: UNA toma concreta. Pequeño a propósito (alta concurrencia)."""

    def __init__(self, *, id: DoseOccurrenceId, patient_id: str, prescription_id: str,
                 medication_name: str, dose_label: str, scheduled_at: datetime,
                 window: IntakeWindow, status: OccurrenceStatus = OccurrenceStatus.SCHEDULED,
                 taken_at: datetime | None = None, timeliness: str | None = None,
                 confirmations: list[Confirmation] | None = None,
                 updated_at: datetime | None = None, version: int = 0) -> None:
        self.id = id
        self.patient_id = patient_id
        self.prescription_id = prescription_id
        self.medication_name = medication_name
        self.dose_label = dose_label
        self.scheduled_at = scheduled_at
        self.window = window
        self.status = status
        self.taken_at = taken_at
        self.timeliness = timeliness
        self.confirmations: list[Confirmation] = confirmations or []
        self.updated_at = updated_at or scheduled_at
        self.version = version
        self._events: list[DomainEvent] = []

    # --- comportamiento -------------------------------------------------
    def confirm(self, confirmation: Confirmation, now: datetime,
                window_policy: ConfirmationWindowPolicy | None = None,
                resolver: ConflictResolutionPolicy | None = None) -> ConfirmOutcome:
        window_policy = window_policy or ConfirmationWindowPolicy()
        resolver = resolver or ConflictResolutionPolicy()
        window_policy.validate_not_future(confirmation.taken_at, now)

        # Invariante 2: idempotencia por confirmation_id
        if any(c.confirmation_id == confirmation.confirmation_id for c in self.confirmations):
            return ConfirmOutcome.DUPLICATE

        self.confirmations.append(confirmation)
        self.updated_at = now

        if self.status == OccurrenceStatus.TAKEN:
            # Invariante 3: primera toma real gana; se conservan ambas fuentes (auditoría)
            self.taken_at = resolver.earliest(self.taken_at, confirmation.taken_at)
            self.timeliness = window_policy.classify(self.taken_at, self.window)
            self._events.append(DoseConfirmationMerged(
                occurred_at=now, occurrence_id=self.id.value, patient_id=self.patient_id,
                source=confirmation.source.value))
            return ConfirmOutcome.MERGED

        # Invariantes 4 y 6: desde SCHEDULED, MISSED o CANCELLED siempre se acepta.
        # La puntualidad se mide con taken_at (la hora real), no con la hora de llegada.
        self.status = OccurrenceStatus.TAKEN
        self.taken_at = confirmation.taken_at
        self.timeliness = window_policy.classify(self.taken_at, self.window)
        self._events.append(DoseConfirmed(
            occurred_at=now, occurrence_id=self.id.value, patient_id=self.patient_id,
            medication_name=self.medication_name, source=confirmation.source.value,
            taken_at=self.taken_at, timeliness=self.timeliness))
        return ConfirmOutcome.CONFIRMED

    def mark_missed(self, now: datetime, policy: MissedDosePolicy | None = None) -> bool:
        policy = policy or MissedDosePolicy()
        if self.status != OccurrenceStatus.SCHEDULED or not policy.is_missed(self.window, now):
            return False
        self.status = OccurrenceStatus.MISSED
        self.updated_at = now
        self._events.append(DoseMissed(
            occurred_at=now, occurrence_id=self.id.value, patient_id=self.patient_id,
            medication_name=self.medication_name, scheduled_at=self.scheduled_at))
        return True

    def cancel(self, now: datetime) -> bool:
        if self.status != OccurrenceStatus.SCHEDULED:
            return False
        self.status = OccurrenceStatus.CANCELLED
        self.updated_at = now
        return True

    def reinstate(self, now: datetime) -> bool:
        if self.status != OccurrenceStatus.CANCELLED or self.confirmations:
            return False
        self.status = OccurrenceStatus.SCHEDULED
        self.updated_at = now
        return True

    def pull_events(self) -> list[DomainEvent]:
        events, self._events = self._events, []
        return events

    def require_status(self, *allowed: OccurrenceStatus) -> None:
        if self.status not in allowed:
            raise InvalidTransition(f"Estado {self.status} no permitido")
