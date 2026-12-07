from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum

from dosia.shared_kernel.errors import DomainError
from dosia.shared_kernel.events import DomainEvent
from dosia.shared_kernel.types import IanaTimeZone


class CarePermission(str, Enum):
    VIEW_DOSES = "VIEW_DOSES"
    EDIT_PLAN = "EDIT_PLAN"
    RECEIVE_ALERTS = "RECEIVE_ALERTS"


@dataclass(frozen=True)
class AccessibilityPreferences:
    font_scale: float = 1.0
    voice_enabled: bool = True
    high_contrast: bool = True


@dataclass(frozen=True, kw_only=True)
class CaregiverLinked(DomainEvent):
    patient_id: str
    caregiver_id: str


@dataclass(frozen=True, kw_only=True)
class CaregiverRevoked(DomainEvent):
    patient_id: str
    caregiver_id: str


@dataclass(frozen=True, kw_only=True)
class PatientTimeZoneChanged(DomainEvent):
    patient_id: str
    time_zone: str


@dataclass
class Patient:
    """Aggregate Root."""

    id: str
    name: str
    time_zone: IanaTimeZone
    preferences: AccessibilityPreferences = field(default_factory=AccessibilityPreferences)
    _events: list[DomainEvent] = field(default_factory=list, repr=False)

    def change_time_zone(self, zone: IanaTimeZone, now: datetime) -> None:
        if zone == self.time_zone:
            return
        self.time_zone = zone
        self._events.append(PatientTimeZoneChanged(
            occurred_at=now, patient_id=self.id, time_zone=zone.name))

    def pull_events(self) -> list[DomainEvent]:
        events, self._events = self._events, []
        return events


@dataclass(frozen=True)
class CaregiverMembership:
    caregiver_id: str
    name: str
    permissions: frozenset[CarePermission]
    consent_active: bool = True


@dataclass
class CareCircle:
    """Aggregate Root: un cuidador solo accede con consentimiento vigente."""

    patient_id: str
    members: dict[str, CaregiverMembership] = field(default_factory=dict)
    _events: list[DomainEvent] = field(default_factory=list, repr=False)

    def link(self, caregiver_id: str, name: str, permissions: set[CarePermission], now: datetime) -> None:
        if not permissions:
            raise DomainError("Un cuidador necesita al menos un permiso")
        self.members[caregiver_id] = CaregiverMembership(caregiver_id, name, frozenset(permissions))
        self._events.append(CaregiverLinked(occurred_at=now, patient_id=self.patient_id, caregiver_id=caregiver_id))

    def revoke(self, caregiver_id: str, now: datetime) -> None:
        if self.members.pop(caregiver_id, None) is not None:  # revocación inmediata
            self._events.append(CaregiverRevoked(occurred_at=now, patient_id=self.patient_id, caregiver_id=caregiver_id))

    def can(self, caregiver_id: str, permission: CarePermission) -> bool:
        m = self.members.get(caregiver_id)
        return bool(m and m.consent_active and permission in m.permissions)

    def recipients_for_alerts(self) -> list[CaregiverMembership]:
        return [m for m in self.members.values()
                if m.consent_active and CarePermission.RECEIVE_ALERTS in m.permissions]

    def pull_events(self) -> list[DomainEvent]:
        events, self._events = self._events, []
        return events
