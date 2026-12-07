"""Output Ports del contexto Prescription."""
from __future__ import annotations

from datetime import datetime
from typing import Protocol

from dosia.prescription.domain.dose_occurrence import DoseOccurrence
from dosia.prescription.domain.treatment_plan import TreatmentPlan


class DoseOccurrenceRepository(Protocol):
    def get(self, occurrence_id: str) -> DoseOccurrence | None: ...
    def add_if_absent(self, occurrence: DoseOccurrence) -> bool:
        """True si insertó; False si ya existía (restricción UNIQUE)."""
    def save(self, occurrence: DoseOccurrence) -> None:
        """Optimistic locking por `version`. Lanza ConcurrencyError."""
    def list_between(self, patient_id: str, start: datetime, end: datetime) -> list[DoseOccurrence]: ...
    def list_scheduled_from(self, patient_id: str, start: datetime) -> list[DoseOccurrence]: ...
    def list_overdue(self, now: datetime) -> list[DoseOccurrence]: ...
    def list_changed_since(self, patient_id: str, cursor: int, limit: int = 500) -> tuple[list[DoseOccurrence], int]:
        """Devuelve (cambios, nuevo_cursor). Cursor monótono, independiente de relojes."""


class TreatmentPlanRepository(Protocol):
    def get(self, patient_id: str) -> TreatmentPlan | None: ...
    def save(self, plan: TreatmentPlan) -> None: ...
    def list_patient_ids(self) -> list[str]: ...
