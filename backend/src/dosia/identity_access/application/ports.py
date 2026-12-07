from __future__ import annotations

from typing import Protocol

from dosia.identity_access.domain.model import CareCircle, Patient


class PatientRepository(Protocol):
    def get(self, patient_id: str) -> Patient | None: ...
    def save(self, patient: Patient) -> None: ...


class CareCircleRepository(Protocol):
    def get(self, patient_id: str) -> CareCircle: ...
    def save(self, circle: CareCircle) -> None: ...
