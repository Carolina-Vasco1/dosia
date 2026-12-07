from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from dosia.identity_access.domain.model import CarePermission
from dosia.shared_kernel.errors import DomainError

router = APIRouter(tags=["identity"])


class PatientBody(BaseModel):
    id: str
    name: str
    time_zone: str = "America/Guayaquil"


class CaregiverBody(BaseModel):
    caregiver_id: str
    name: str
    permissions: set[CarePermission] = {CarePermission.VIEW_DOSES, CarePermission.RECEIVE_ALERTS}


class TimeZoneBody(BaseModel):
    time_zone: str


def _c(request: Request):
    return request.app.state.container


@router.post("/patients", status_code=201)
def register_patient(body: PatientBody, request: Request):
    try:
        p = _c(request).register_patient.execute(body.id, body.name, body.time_zone)
    except (DomainError, ValueError) as exc:
        raise HTTPException(422, str(exc))
    return {"id": p.id, "name": p.name, "time_zone": p.time_zone.name}


@router.put("/patients/{patient_id}/time-zone")
def change_time_zone(patient_id: str, body: TimeZoneBody, request: Request):
    try:
        _c(request).change_time_zone.execute(patient_id, body.time_zone)
    except (DomainError, ValueError) as exc:
        raise HTTPException(422, str(exc))
    return {"ok": True}


@router.post("/patients/{patient_id}/caregivers", status_code=201)
def link_caregiver(patient_id: str, body: CaregiverBody, request: Request):
    try:
        _c(request).link_caregiver.execute(patient_id, body.caregiver_id, body.name, set(body.permissions))
    except DomainError as exc:
        raise HTTPException(422, str(exc))
    return {"ok": True}


@router.delete("/patients/{patient_id}/caregivers/{caregiver_id}")
def revoke_caregiver(patient_id: str, caregiver_id: str, request: Request):
    _c(request).revoke_caregiver.execute(patient_id, caregiver_id)
    return {"ok": True}
