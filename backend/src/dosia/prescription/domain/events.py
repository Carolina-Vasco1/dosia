from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from dosia.shared_kernel.events import DomainEvent


@dataclass(frozen=True, kw_only=True)
class DoseConfirmed(DomainEvent):
    occurrence_id: str
    patient_id: str
    medication_name: str
    source: str
    taken_at: datetime
    timeliness: str


@dataclass(frozen=True, kw_only=True)
class DoseConfirmationMerged(DomainEvent):
    occurrence_id: str
    patient_id: str
    source: str


@dataclass(frozen=True, kw_only=True)
class DoseMissed(DomainEvent):
    occurrence_id: str
    patient_id: str
    medication_name: str
    scheduled_at: datetime


@dataclass(frozen=True, kw_only=True)
class TreatmentPlanChanged(DomainEvent):
    patient_id: str
