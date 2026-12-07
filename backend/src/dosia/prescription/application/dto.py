from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from dosia.prescription.domain.dose_occurrence import DoseOccurrence
from dosia.shared_kernel.types import iso


@dataclass(frozen=True)
class DoseDTO:
    id: str
    patient_id: str
    prescription_id: str
    medication_name: str
    dose_label: str
    scheduled_at: str
    opens_at: str
    closes_at: str
    status: str
    taken_at: str | None
    timeliness: str | None
    version: int

    @classmethod
    def from_domain(cls, o: DoseOccurrence) -> "DoseDTO":
        return cls(o.id.value, o.patient_id, o.prescription_id, o.medication_name,
                   o.dose_label, iso(o.scheduled_at), iso(o.window.opens_at),
                   iso(o.window.closes_at), o.status.value,
                   iso(o.taken_at) if o.taken_at else None, o.timeliness, o.version)

    def to_dict(self) -> dict:
        return self.__dict__.copy()


