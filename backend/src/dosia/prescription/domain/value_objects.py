from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from enum import Enum
from typing import NewType

from dosia.shared_kernel.types import IanaTimeZone, iso, utc

MedicationId = NewType("MedicationId", str)
PrescriptionId = NewType("PrescriptionId", str)


class DoseUnit(str, Enum):
    TABLET = "pastilla"
    CAPSULE = "cápsula"
    ML = "ml"
    MG = "mg"
    DROP = "gota"


class IntakeSource(str, Enum):
    APP = "APP"
    DEVICE = "DEVICE"
    CAREGIVER = "CAREGIVER"


@dataclass(frozen=True)
class DoseRegimen:
    """Qué se toma y cuánto: '1 pastilla de Losartán'."""

    medication_id: MedicationId
    medication_name: str
    active_ingredient: str
    quantity: Decimal
    unit: DoseUnit

    def __post_init__(self) -> None:
        if self.quantity <= 0:
            raise ValueError("La cantidad de la dosis debe ser > 0")

    @property
    def label(self) -> str:
        q = self.quantity.normalize()
        qtxt = f"{q:f}"
        unit = self.unit.value
        if self.unit in (DoseUnit.TABLET, DoseUnit.CAPSULE, DoseUnit.DROP) and q != 1:
            unit = {"pastilla": "pastillas", "cápsula": "cápsulas", "gota": "gotas"}[unit]
        return f"{qtxt} {unit}"


@dataclass(frozen=True)
class IntakeWindow:
    """Ventana de tolerancia alrededor de la hora programada (instantes UTC)."""

    opens_at: datetime
    closes_at: datetime

    def __post_init__(self) -> None:
        if self.closes_at <= self.opens_at:
            raise ValueError("La ventana debe cerrar después de abrir")

    @classmethod
    def around(cls, scheduled_at: datetime,
               before: timedelta = timedelta(minutes=30),
               after: timedelta = timedelta(hours=2)) -> "IntakeWindow":
        return cls(utc(scheduled_at) - before, utc(scheduled_at) + after)

    def contains(self, instant: datetime) -> bool:
        return self.opens_at <= instant <= self.closes_at


@dataclass(frozen=True)
class Schedule:
    """Recurrencia en HORA LOCAL + zona. Los instantes se derivan en UTC."""

    local_times: tuple[time, ...]
    zone: IanaTimeZone
    start: date
    end: date | None = None

    def __post_init__(self) -> None:
        if not self.local_times:
            raise ValueError("El horario necesita al menos una hora")
        if self.end is not None and self.end < self.start:
            raise ValueError("end < start")
        object.__setattr__(self, "local_times", tuple(sorted(set(self.local_times))))

    def with_zone(self, zone: IanaTimeZone) -> "Schedule":
        return Schedule(self.local_times, zone, self.start, self.end)

    def instants_between(self, start: datetime, end: datetime) -> list[datetime]:
        """Instantes UTC programados en [start, end)."""
        tz = self.zone.zone
        start, end = utc(start), utc(end)
        day = start.astimezone(tz).date() - timedelta(days=1)
        last = end.astimezone(tz).date() + timedelta(days=1)
        out: list[datetime] = []
        while day <= last:
            in_range = day >= self.start and (self.end is None or day <= self.end)
            if in_range:
                for t in self.local_times:
                    instant = utc(datetime.combine(day, t, tzinfo=tz))
                    if start <= instant < end:
                        out.append(instant)
            day += timedelta(days=1)
        return sorted(out)


@dataclass(frozen=True)
class DoseOccurrenceId:
    """Determinista: la misma toma siempre produce el mismo id (idempotencia natural)."""

    value: str

    @classmethod
    def make(cls, prescription_id: str, scheduled_at: datetime) -> "DoseOccurrenceId":
        raw = f"{prescription_id}|{iso(scheduled_at)}".encode()
        return cls(hashlib.sha256(raw).hexdigest()[:32])
