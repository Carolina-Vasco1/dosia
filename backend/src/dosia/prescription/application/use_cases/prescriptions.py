from __future__ import annotations

from dataclasses import dataclass
from datetime import date, time
from decimal import Decimal

from dosia.prescription.application.ports import DoseOccurrenceRepository, TreatmentPlanRepository
from dosia.prescription.application.reconcile import ReconcileReport, reconcile_occurrences
from dosia.prescription.domain.events import TreatmentPlanChanged
from dosia.prescription.domain.treatment_plan import OccurrenceGenerator, Prescription, TreatmentPlan
from dosia.prescription.domain.value_objects import DoseRegimen, DoseUnit, MedicationId, PrescriptionId, Schedule
from dosia.shared_kernel.clock import ClockPort
from dosia.shared_kernel.errors import DomainError
from dosia.shared_kernel.events import EventPublisher
from dosia.shared_kernel.types import IanaTimeZone, iso


@dataclass(frozen=True)
class NewPrescription:
    medication_name: str
    active_ingredient: str
    quantity: Decimal
    unit: DoseUnit
    local_times: tuple[time, ...]
    start: date | None = None
    end: date | None = None


@dataclass(frozen=True)
class PrescriptionView:
    id: str
    medication_name: str
    quantity: str
    unit: str
    times: list[str]
    start: date
    end: date | None


class UpsertPrescription:
    """Agrega o modifica UNA pastilla del plan (crea el plan si no existe) y materializa las tomas."""

    def __init__(self, plans: TreatmentPlanRepository, occurrences: DoseOccurrenceRepository,
                 publisher: EventPublisher, clock: ClockPort, generator: OccurrenceGenerator | None = None) -> None:
        self._plans, self._occ, self._pub, self._clock = plans, occurrences, publisher, clock
        self._gen = generator or OccurrenceGenerator()

    def execute(self, patient_id: str, prescription_id: str, data: NewPrescription,
                default_zone: str = "America/Guayaquil") -> ReconcileReport:
        if not data.medication_name.strip():
            raise DomainError("El nombre del medicamento es obligatorio")
        plan = self._plans.get(patient_id) or TreatmentPlan(patient_id, IanaTimeZone(default_zone))
        now = self._clock.now()
        start = data.start or now.astimezone(plan.zone.zone).date()
        plan.upsert(Prescription(
            id=PrescriptionId(prescription_id),
            regimen=DoseRegimen(MedicationId(prescription_id), data.medication_name.strip(),
                                (data.active_ingredient or data.medication_name).strip(), data.quantity, data.unit),
            schedule=Schedule(data.local_times, plan.zone, start, data.end)))
        self._plans.save(plan)
        report = reconcile_occurrences(self._occ, self._gen, plan, now)
        self._pub.publish([TreatmentPlanChanged(occurred_at=now, patient_id=patient_id)])
        return report


class RemovePrescription:
    def __init__(self, plans: TreatmentPlanRepository, occurrences: DoseOccurrenceRepository,
                 publisher: EventPublisher, clock: ClockPort, generator: OccurrenceGenerator | None = None) -> None:
        self._plans, self._occ, self._pub, self._clock = plans, occurrences, publisher, clock
        self._gen = generator or OccurrenceGenerator()

    def execute(self, patient_id: str, prescription_id: str) -> None:
        plan = self._plans.get(patient_id)
        if plan is None:
            return
        plan.deactivate(prescription_id)
        self._plans.save(plan)
        now = self._clock.now()
        reconcile_occurrences(self._occ, self._gen, plan, now)
        if hasattr(self._occ, "cancel_by_prescription"):
            self._occ.cancel_by_prescription(patient_id, prescription_id, iso(now))
        self._pub.publish([TreatmentPlanChanged(occurred_at=now, patient_id=patient_id)])


class ListPrescriptions:
    def __init__(self, plans: TreatmentPlanRepository) -> None:
        self._plans = plans

    def execute(self, patient_id: str) -> list[PrescriptionView]:
        plan = self._plans.get(patient_id)
        if plan is None:
            return []
        return [PrescriptionView(p.id, p.regimen.medication_name, f"{p.regimen.quantity.normalize():f}",
                                 p.regimen.unit.value, [t.strftime("%H:%M") for t in p.schedule.local_times],
                                 p.schedule.start, p.schedule.end)
                for p in plan.active_prescriptions]