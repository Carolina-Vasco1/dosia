"""Servicio de aplicación: alinea las tomas materializadas con el plan vigente."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from dosia.prescription.domain.dose_occurrence import OccurrenceStatus
from dosia.prescription.domain.treatment_plan import OccurrenceGenerator, TreatmentPlan

from .ports import DoseOccurrenceRepository

DEFAULT_HORIZON = timedelta(hours=72)


@dataclass(frozen=True)
class ReconcileReport:
    created: int
    cancelled: int
    reinstated: int


def reconcile_occurrences(repo: DoseOccurrenceRepository, generator: OccurrenceGenerator,
                          plan: TreatmentPlan, now: datetime,
                          horizon: timedelta = DEFAULT_HORIZON) -> ReconcileReport:
    desired = {o.id.value: o for o in generator.generate(plan, now, now + horizon)}
    created = cancelled = reinstated = 0

    # 1) cancelar futuras SCHEDULED que ya no corresponden (cambio de horario/zona/baja)
    for existing in repo.list_scheduled_from(plan.patient_id, now):
        if existing.id.value not in desired and existing.cancel(now):
            repo.save(existing)
            cancelled += 1

    # 2) crear las que faltan (idempotente) o reactivar canceladas que vuelven a ser válidas
    for occ_id, occ in desired.items():
        if repo.add_if_absent(occ):
            created += 1
            continue
        current = repo.get(occ_id)
        if current is None:
            continue
        if current.status == OccurrenceStatus.CANCELLED and current.reinstate(now):
            repo.save(current)
            reinstated += 1
        elif current.status == OccurrenceStatus.SCHEDULED and (
            current.medication_name != occ.medication_name or current.dose_label != occ.dose_label
        ):
            current.medication_name = occ.medication_name
            current.dose_label = occ.dose_label
            current.updated_at = now
            repo.save(current)
    return ReconcileReport(created, cancelled, reinstated)
