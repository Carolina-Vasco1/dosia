from __future__ import annotations

from dosia.identity_access.application.ports import CareCircleRepository, PatientRepository
from dosia.identity_access.domain.model import CarePermission, Patient
from dosia.shared_kernel.clock import ClockPort
from dosia.shared_kernel.errors import DomainError
from dosia.shared_kernel.events import EventPublisher
from dosia.shared_kernel.types import IanaTimeZone


class RegisterPatient:
    def __init__(self, patients: PatientRepository) -> None:
        self._patients = patients

    def execute(self, patient_id: str, name: str, time_zone: str) -> Patient:
        if self._patients.get(patient_id):
            raise DomainError("Paciente ya registrado")
        patient = Patient(patient_id, name, IanaTimeZone(time_zone))
        self._patients.save(patient)
        return patient


class LinkCaregiver:
    def __init__(self, circles: CareCircleRepository, publisher: EventPublisher, clock: ClockPort) -> None:
        self._circles, self._pub, self._clock = circles, publisher, clock

    def execute(self, patient_id: str, caregiver_id: str, name: str, permissions: set[CarePermission]) -> None:
        circle = self._circles.get(patient_id)
        circle.link(caregiver_id, name, permissions, self._clock.now())
        self._circles.save(circle)
        self._pub.publish(circle.pull_events())


class RevokeCaregiver:
    def __init__(self, circles: CareCircleRepository, publisher: EventPublisher, clock: ClockPort) -> None:
        self._circles, self._pub, self._clock = circles, publisher, clock

    def execute(self, patient_id: str, caregiver_id: str) -> None:
        circle = self._circles.get(patient_id)
        circle.revoke(caregiver_id, self._clock.now())
        self._circles.save(circle)
        self._pub.publish(circle.pull_events())


class ChangePatientTimeZone:
    def __init__(self, patients: PatientRepository, publisher: EventPublisher, clock: ClockPort) -> None:
        self._patients, self._pub, self._clock = patients, publisher, clock

    def execute(self, patient_id: str, time_zone: str) -> None:
        patient = self._patients.get(patient_id)
        if patient is None:
            raise DomainError("Paciente no encontrado")
        patient.change_time_zone(IanaTimeZone(time_zone), self._clock.now())
        self._patients.save(patient)
        self._pub.publish(patient.pull_events())
