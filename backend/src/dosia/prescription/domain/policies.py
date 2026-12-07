from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from .errors import FutureTakenAtError
from .value_objects import IntakeWindow


class Timeliness(str):
    EARLY = "EARLY"
    ON_TIME = "ON_TIME"
    LATE = "LATE"


@dataclass(frozen=True)
class ConfirmationWindowPolicy:
    """Clasifica una confirmación. NUNCA la rechaza por tardía (registro clínico)."""

    future_tolerance: timedelta = timedelta(minutes=5)

    def validate_not_future(self, taken_at: datetime, now: datetime) -> None:
        if taken_at > now + self.future_tolerance:
            raise FutureTakenAtError(f"taken_at {taken_at} es posterior a now {now}")

    def classify(self, taken_at: datetime, window: IntakeWindow) -> str:
        if taken_at < window.opens_at:
            return Timeliness.EARLY
        if taken_at > window.closes_at:
            return Timeliness.LATE
        return Timeliness.ON_TIME


class ConflictResolutionPolicy:
    """Dos confirmaciones de la misma toma: gana la primera toma real (taken_at más temprano)."""

    def earliest(self, current: datetime | None, incoming: datetime) -> datetime:
        return incoming if current is None else min(current, incoming)


@dataclass(frozen=True)
class MissedDosePolicy:
    def is_missed(self, window: IntakeWindow, now: datetime) -> bool:
        return now > window.closes_at
