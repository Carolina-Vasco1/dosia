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
from dosia.shared_kernel.events import EventPublisher
from dosia.shared_kernel.types import IanaTimeZone


@dataclass(frozen=True)
class PrescriptionInput:
    id: str
    medication_name: str
    active_ingredient: str
    quantity: Decimal
    unit: DoseUnit
    local_times: tuple[time, ...]
    start: date
    end: date | None = None
    active: bool = True


@dataclass(frozen=True)
class SaveTreatmentPlanCommand:
    patient_id: str
    time_zone: str
    prescriptions: tuple[PrescriptionInput, ...]


class SaveTreatmentPlan:
    def __init__(self, plans: TreatmentPlanRepository, occurrences: DoseOccurrenceRepository,
                 publisher: EventPublisher, clock: ClockPort,
                 generator: OccurrenceGenerator | None = None) -> None:
        self._plans, self._occ, self._pub, self._clock = plans, occurrences, publisher, clock
        self._gen = generator or OccurrenceGenerator()

    def execute(self, cmd: SaveTreatmentPlanCommand) -> ReconcileReport:
        zone = IanaTimeZone(cmd.time_zone)
        plan = TreatmentPlan(patient_id=cmd.patient_id, zone=zone)
        for p in cmd.prescriptions:
            plan.upsert(Prescription(
                id=PrescriptionId(p.id),
                regimen=DoseRegimen(MedicationId(p.id), p.medication_name, p.active_ingredient,
                                    p.quantity, p.unit),
                schedule=Schedule(p.local_times, zone, p.start, p.end),
                active=p.active))
        self._plans.save(plan)
        now = self._clock.now()
        report = reconcile_occurrences(self._occ, self._gen, plan, now)
        self._pub.publish([TreatmentPlanChanged(occurred_at=now, patient_id=cmd.patient_id)])
        return report


class ReanchorSchedules:
    """Reacción a PatientTimeZoneChanged: mismas horas locales, nueva zona."""

    def __init__(self, plans: TreatmentPlanRepository, occurrences: DoseOccurrenceRepository,
                 publisher: EventPublisher, clock: ClockPort,
                 generator: OccurrenceGenerator | None = None) -> None:
        self._plans, self._occ, self._pub, self._clock = plans, occurrences, publisher, clock
        self._gen = generator or OccurrenceGenerator()

    def execute(self, patient_id: str, new_zone: str) -> ReconcileReport | None:
        plan = self._plans.get(patient_id)
        if plan is None:
            return None
        plan.change_zone(IanaTimeZone(new_zone))
        self._plans.save(plan)
        now = self._clock.now()
        report = reconcile_occurrences(self._occ, self._gen, plan, now)
        self._pub.publish([TreatmentPlanChanged(occurred_at=now, patient_id=patient_id)])
        return report


class RollOccurrenceHorizon:
    """Job periódico: mantiene siempre ~72 h de tomas materializadas para uso offline."""

    def __init__(self, plans: TreatmentPlanRepository, occurrences: DoseOccurrenceRepository,
                 clock: ClockPort, generator: OccurrenceGenerator | None = None) -> None:
        self._plans, self._occ, self._clock = plans, occurrences, clock
        self._gen = generator or OccurrenceGenerator()

    def execute(self) -> int:
        total = 0
        for pid in self._plans.list_patient_ids():
            plan = self._plans.get(pid)
            if plan:
                total += reconcile_occurrences(self._occ, self._gen, plan, self._clock.now()).created
        return total


class MarkMissedDoses:
    def __init__(self, occurrences: DoseOccurrenceRepository, publisher: EventPublisher,
                 clock: ClockPort) -> None:
        self._occ, self._pub, self._clock = occurrences, publisher, clock

    def execute(self) -> int:
        now, count = self._clock.now(), 0
        for occ in self._occ.list_overdue(now):
            if occ.mark_missed(now):
                self._occ.save(occ)
                self._pub.publish(occ.pull_events())
                count += 1
        return count
