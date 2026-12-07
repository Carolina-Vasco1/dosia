"""Shared Kernel mínimo: solo tipos sin comportamiento de negocio."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import NewType
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

PatientId = NewType("PatientId", str)


def utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        raise ValueError("Se requiere un datetime con zona horaria (no naive).")
    return dt.astimezone(timezone.utc)


def iso(dt: datetime) -> str:
    """ISO-8601 UTC de ancho fijo (ordenable lexicográficamente)."""
    return utc(dt).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def parse_instant(value: str) -> datetime:
    return utc(datetime.fromisoformat(value.replace("Z", "+00:00")))


@dataclass(frozen=True)
class IanaTimeZone:
    name: str

    def __post_init__(self) -> None:
        try:
            ZoneInfo(self.name)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError(f"Zona horaria IANA inválida: {self.name}") from exc

    @property
    def zone(self) -> ZoneInfo:
        return ZoneInfo(self.name)


@dataclass(frozen=True)
class IdempotencyKey:
    value: str

    def __post_init__(self) -> None:
        if not self.value.strip():
            raise ValueError("IdempotencyKey vacío")
