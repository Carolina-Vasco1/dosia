"""Primary/Driving adapter HTTP del contexto Prescription."""
from __future__ import annotations

from datetime import date, datetime, time
from decimal import Decimal

import uuid
from dataclasses import asdict

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from dosia.prescription.application.errors import ConcurrencyError, OccurrenceNotFound
from dosia.prescription.application.use_cases.confirm_dose import ConfirmDose, ConfirmDoseCommand
from dosia.prescription.application.use_cases.prescriptions import NewPrescription
from dosia.prescription.application.use_cases.treatment_plan import PrescriptionInput, SaveTreatmentPlanCommand
from dosia.prescription.domain.errors import FutureTakenAtError
from dosia.shared_kernel.errors import DomainError
from dosia.prescription.domain.value_objects import DoseUnit, IntakeSource

router = APIRouter(tags=["prescription"])


class PrescriptionBody(BaseModel):
    id: str
    medication_name: str
    active_ingredient: str | None = None
    quantity: Decimal = Field(gt=0)
    unit: DoseUnit = DoseUnit.TABLET
    local_times: list[time] = Field(min_length=1)
    start: date
    end: date | None = None
    active: bool = True


class TreatmentPlanBody(BaseModel):
    time_zone: str = "America/Guayaquil"
    prescriptions: list[PrescriptionBody]


class ConfirmBody(BaseModel):
    occurrence_id: str
    confirmation_id: str
    taken_at: datetime
    source: IntakeSource = IntakeSource.APP


class SyncBody(BaseModel):
    items: list[ConfirmBody] = Field(max_length=200)


def _c(request: Request):
    return request.app.state.container


@router.put("/patients/{patient_id}/treatment-plan")
def save_plan(patient_id: str, body: TreatmentPlanBody, request: Request):
    cmd = SaveTreatmentPlanCommand(patient_id, body.time_zone, tuple(
        PrescriptionInput(p.id, p.medication_name, p.active_ingredient or p.medication_name,
                          p.quantity, p.unit, tuple(p.local_times), p.start, p.end, p.active)
        for p in body.prescriptions))
    try:
        report = _c(request).save_treatment_plan.execute(cmd)
    except (ValueError, DomainError) as exc:
        raise HTTPException(422, str(exc))
    return report.__dict__


@router.get("/patients/{patient_id}/doses/current")
def current_dose(patient_id: str, request: Request):
    dose = _c(request).get_current_dose.execute(patient_id)
    return dose.to_dict() if dose else None


@router.get("/patients/{patient_id}/doses/next")
def next_dose(patient_id: str, request: Request):
    dose = _c(request).get_next_dose.execute(patient_id)
    return dose.to_dict() if dose else None


@router.post("/doses/confirm")
def confirm(body: ConfirmBody, request: Request):
    try:
        res = _c(request).confirm_dose.execute(ConfirmDoseCommand(
            body.occurrence_id, body.confirmation_id, body.taken_at, body.source))
    except OccurrenceNotFound:
        raise HTTPException(404, "Toma no encontrada")
    except FutureTakenAtError as exc:
        raise HTTPException(422, str(exc))
    return {"outcome": res.outcome.value, "dose": res.dose.to_dict()}


@router.post("/sync/doses")
def sync_doses(body: SyncBody, request: Request):
    """Drena la outbox del cliente. Errores por ítem; nunca falla el lote completo.
    `retry=false` => error permanente (el cliente debe marcarlo rechazado)."""
    use_case: ConfirmDose = _c(request).confirm_dose
    results = []
    for item in body.items:
        base = {"occurrence_id": item.occurrence_id, "confirmation_id": item.confirmation_id}
        try:
            res = use_case.execute(ConfirmDoseCommand(
                item.occurrence_id, item.confirmation_id, item.taken_at, item.source))
            results.append({**base, "outcome": res.outcome.value, "status": res.dose.status, "retry": False})
        except OccurrenceNotFound:
            results.append({**base, "outcome": "REJECTED", "error": "NOT_FOUND", "retry": False})
        except FutureTakenAtError:
            results.append({**base, "outcome": "REJECTED", "error": "FUTURE_TIMESTAMP", "retry": False})
        except ConcurrencyError:
            results.append({**base, "outcome": "ERROR", "error": "CONCURRENCY", "retry": True})
    return {"results": results}


@router.get("/sync/changes")
def pull_changes(patient_id: str, request: Request, cursor: int = 0):
    doses, new_cursor = _c(request).pull_changes.execute(patient_id, cursor)
    return {"cursor": new_cursor, "occurrences": [d.to_dict() for d in doses]}




class NewPrescriptionBody(BaseModel):
    medication_name: str = Field(min_length=1, max_length=80)
    active_ingredient: str | None = None
    quantity: Decimal = Field(default=Decimal("1"), gt=0)
    unit: DoseUnit = DoseUnit.TABLET
    local_times: list[time] = Field(min_length=1, max_length=12)
    start: date | None = None
    end: date | None = None


@router.get("/patients/{patient_id}/prescriptions")
def list_prescriptions(patient_id: str, request: Request):
    return {"prescriptions": [asdict(p) for p in _c(request).list_prescriptions.execute(patient_id)]}


@router.post("/patients/{patient_id}/prescriptions", status_code=201)
def add_prescription(patient_id: str, body: NewPrescriptionBody, request: Request):
    c = _c(request)
    patient = c.patients.get(patient_id)
    zone = patient.time_zone.name if patient else "America/Guayaquil"
    rx_id = f"rx-{uuid.uuid4().hex[:8]}"
    try:
        report = c.upsert_prescription.execute(patient_id, rx_id, NewPrescription(
            body.medication_name, body.active_ingredient or body.medication_name,
            body.quantity, body.unit, tuple(body.local_times), body.start, body.end), default_zone=zone)
    except (ValueError, DomainError) as exc:
        raise HTTPException(422, str(exc))
    return {"id": rx_id, **report.__dict__}


@router.put("/patients/{patient_id}/prescriptions/{prescription_id}")
def update_prescription(patient_id: str, prescription_id: str, body: NewPrescriptionBody, request: Request):
    c = _c(request)
    plan = c.plans.get(patient_id)
    if not plan or not any(p.id == prescription_id and p.active for p in plan.prescriptions):
        raise HTTPException(404, "Pastilla no encontrada")
    patient = c.patients.get(patient_id)
    zone = patient.time_zone.name if patient else "America/Guayaquil"
    try:
        report = c.upsert_prescription.execute(patient_id, prescription_id, NewPrescription(
            body.medication_name, body.active_ingredient or body.medication_name,
            body.quantity, body.unit, tuple(body.local_times), body.start, body.end), default_zone=zone)
    except (ValueError, DomainError) as exc:
        raise HTTPException(422, str(exc))
    return {"id": prescription_id, **report.__dict__}


@router.delete("/patients/{patient_id}/prescriptions/{prescription_id}")
def remove_prescription(patient_id: str, prescription_id: str, request: Request):
    c = _c(request)
    plan = c.plans.get(patient_id)
    if not plan or not any(p.id == prescription_id and p.active for p in plan.prescriptions):
        raise HTTPException(404, "Pastilla no encontrada")
    c.remove_prescription.execute(patient_id, prescription_id)
    return {"ok": True}
