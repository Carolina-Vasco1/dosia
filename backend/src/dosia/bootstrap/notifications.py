"""Driven adapter de notificaciones a cuidadores (log + bandeja en memoria). Sustituible por push/FCM."""
from __future__ import annotations

import logging
from dataclasses import dataclass

from dosia.identity_access.application.ports import CareCircleRepository

log = logging.getLogger("dosia.notify")


@dataclass(frozen=True)
class Notification:
    caregiver_id: str
    message: str


class LoggingCaregiverNotifier:
    def __init__(self, circles: CareCircleRepository) -> None:
        self._circles = circles
        self.sent: list[Notification] = []

    def notify_caregivers(self, patient_id: str, message: str) -> None:
        for member in self._circles.get(patient_id).recipients_for_alerts():
            self.sent.append(Notification(member.caregiver_id, message))
            log.info("Notificación a %s: %s", member.name, message)
