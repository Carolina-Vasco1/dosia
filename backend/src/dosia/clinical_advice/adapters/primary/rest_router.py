from __future__ import annotations

from dataclasses import asdict

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

router = APIRouter(tags=["clinical-advice"])


class AskBody(BaseModel):
    patient_id: str
    question: str = Field(min_length=2, max_length=500)


@router.post("/advice/ask")
def ask(body: AskBody, request: Request):
    return asdict(request.app.state.container.ask_question.execute(body.patient_id, body.question))


@router.get("/patients/{patient_id}/advice/warnings")
def active_warnings(patient_id: str, request: Request):
    """Para precalcular y CACHEAR en el móvil las advertencias de los medicamentos activos."""
    return asdict(request.app.state.container.ask_question.check_active_medications(patient_id))
