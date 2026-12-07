from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from dosia.shared_kernel.errors import DomainError

router = APIRouter(tags=["dispenser"])


class DispenserBody(BaseModel):
    dispenser_id: str


@router.post("/patients/{patient_id}/dispenser", status_code=201)
def register_dispenser(patient_id: str, body: DispenserBody, request: Request):
    try:
        request.app.state.container.register_dispenser.execute(body.dispenser_id, patient_id)
    except DomainError as exc:
        raise HTTPException(422, str(exc))
    return {"ok": True}


@router.get("/patients/{patient_id}/pillbox")
def pillbox(patient_id: str, request: Request):
    return request.app.state.container.get_dispenser_status.execute(patient_id).__dict__
