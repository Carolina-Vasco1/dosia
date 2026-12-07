from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta

from dosia.shared_kernel.types import IanaTimeZone

from .dose_occurrence import DoseOccurrence
from .errors import InvariantViolation
from .value_objects import DoseOccurrenceId, DoseRegimen, IntakeWindow, PrescriptionId, Schedule


@dataclass
class Prescription:
    id: PrescriptionId
    regimen: DoseRegimen
    schedule: Schedule
    active: bool = True


@dataclass
class TreatmentPlan:
    """Aggregate Root: cambia raramente (médico/cuidador). NO contiene las tomas."""

    patient_id: str
    zone: IanaTimeZone
    prescriptions: list[Prescription] = field(default_factory=list)

    def upsert(self, prescription: Prescription) -> None:
        if prescription.schedule.zone != self.zone:
            raise InvariantViolation("La zona del horario debe coincidir con la del plan")
        for i, p in enumerate(self.prescriptions):
            if p.id == prescription.id:
                self.prescriptions[i] = prescription
                return
        self.prescriptions.append(prescription)

    def deactivate(self, prescription_id: str) -> None:
        for p in self.prescriptions:
            if p.id == prescription_id:
                p.active = False

    def change_zone(self, zone: IanaTimeZone) -> None:
        self.zone = zone
        for p in self.prescriptions:
            p.schedule = p.schedule.with_zone(zone)

    @property
    def active_prescriptions(self) -> list[Prescription]:
        return [p for p in self.prescriptions if p.active]


class OccurrenceGenerator:
    """Domain Service: materializa tomas para un horizonte móvil (soporte offline)."""

    def __init__(self, before: timedelta = timedelta(minutes=30),
                 after: timedelta = timedelta(hours=2)) -> None:
        self._before, self._after = before, after

    def generate(self, plan: TreatmentPlan, start: datetime, end: datetime) -> list[DoseOccurrence]:
        out: list[DoseOccurrence] = []
        for p in plan.active_prescriptions:
            for instant in p.schedule.instants_between(start, end):
                out.append(DoseOccurrence(
                    id=DoseOccurrenceId.make(p.id, instant),
                    patient_id=plan.patient_id,
                    prescription_id=p.id,
                    medication_name=p.regimen.medication_name,
                    dose_label=p.regimen.label,
                    scheduled_at=instant,
                    window=IntakeWindow.around(instant, self._before, self._after),
                ))
        return out
