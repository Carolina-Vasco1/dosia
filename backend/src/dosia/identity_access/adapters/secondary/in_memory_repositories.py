from __future__ import annotations

from dosia.identity_access.domain.model import CareCircle, Patient


class InMemoryPatientRepository:
    def __init__(self) -> None:
        self._data: dict[str, Patient] = {}

    def get(self, patient_id: str) -> Patient | None:
        return self._data.get(patient_id)

    def save(self, patient: Patient) -> None:
        self._data[patient.id] = patient


class InMemoryCareCircleRepository:
    def __init__(self) -> None:
        self._data: dict[str, CareCircle] = {}

    def get(self, patient_id: str) -> CareCircle:
        return self._data.setdefault(patient_id, CareCircle(patient_id))

    def save(self, circle: CareCircle) -> None:
        self._data[circle.patient_id] = circle
