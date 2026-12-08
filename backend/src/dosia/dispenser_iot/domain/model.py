from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum

from dosia.shared_kernel.errors import DomainError
from dosia.shared_kernel.events import DomainEvent


class ConnectivityMode(str, Enum):
    ONLINE = "ONLINE"
    OFFLINE = "OFFLINE"
    DEGRADED = "DEGRADED"


@dataclass(frozen=True)
class BatteryLevel:
    percent: int
    estimated_autonomy: timedelta

    def __post_init__(self) -> None:
        if not 0 <= self.percent <= 100:
            raise DomainError("La batería debe estar entre 0 y 100")


@dataclass(frozen=True)
class ConnectivityState:
    mode: ConnectivityMode
    since: datetime


@dataclass(frozen=True)
class ClockDrift:
    offset: timedelta  # device_ts - server_now
    measured_at: datetime


@dataclass(frozen=True)
class DeviceEventEnvelope:
    """Sobre canónico (salida del ACL MQTT)."""

    event_id: str
    dispenser_id: str
    seq: int
    device_ts: datetime
    type: str            # dose_dispensed | dose_taken | jam_detected | heartbeat | connectivity
    data: dict


class IngestStatus(str, Enum):
    ACCEPTED = "ACCEPTED"
    DUPLICATE = "DUPLICATE"


@dataclass(frozen=True)
class IngestResult:
    status: IngestStatus
    missing_seqs: tuple[int, ...] = ()


# --- eventos ----------------------------------------------------------
@dataclass(frozen=True, kw_only=True)
class DispenserWentOffline(DomainEvent):
    dispenser_id: str
    patient_id: str


@dataclass(frozen=True, kw_only=True)
class DispenserBackOnline(DomainEvent):
    dispenser_id: str
    patient_id: str


@dataclass(frozen=True, kw_only=True)
class BatteryLow(DomainEvent):
    dispenser_id: str
    patient_id: str
    percent: int
    autonomy_hours: float


@dataclass(frozen=True, kw_only=True)
class ClockDriftDetected(DomainEvent):
    dispenser_id: str
    offset_seconds: float


@dataclass(frozen=True, kw_only=True)
class DispenserJamDetected(DomainEvent):
    dispenser_id: str
    patient_id: str


# --- políticas --------------------------------------------------------
@dataclass(frozen=True)
class LowBatteryPolicy:
    """Umbral por AUTONOMÍA (no solo %): lo que importa es cuántas tomas cubre."""

    min_autonomy: timedelta = timedelta(hours=24)
    min_percent: int = 15

    def is_low(self, b: BatteryLevel) -> bool:
        return b.estimated_autonomy < self.min_autonomy or b.percent <= self.min_percent


@dataclass(frozen=True)
class ClockTrustPolicy:
    max_drift: timedelta = timedelta(seconds=60)

    def correct(self, device_ts: datetime, drift: ClockDrift | None) -> tuple[datetime, bool]:
        """(timestamp_corregido, fue_corregido). Sin deriva medida se confía en el dispositivo."""
        if drift is None or abs(drift.offset) <= self.max_drift:
            return device_ts, False
        return device_ts - drift.offset, True


# --- aggregate --------------------------------------------------------
@dataclass
class Dispenser:
    """Aggregate Root."""

    id: str
    patient_id: str
    battery: BatteryLevel | None = None
    connectivity: ConnectivityState | None = None
    clock_drift: ClockDrift | None = None
    last_seq: int = 0
    missing: set[int] = field(default_factory=set)
    processed_ids: "OrderedDict[str, None]" = field(default_factory=OrderedDict)
    low_battery_alerted: bool = False
    jammed: bool = False
    last_dispensed_occurrence_id: str | None = None
    last_dispensed_at: datetime | None = None
    _events: list[DomainEvent] = field(default_factory=list, repr=False)

    DEDUP_CAPACITY = 2000

    def register_event(self, env: DeviceEventEnvelope) -> IngestResult:
        """Invariantes: event_id ya procesado => sin efectos; seq con huecos => se piden reenvíos."""
        if env.event_id in self.processed_ids:
            return IngestResult(IngestStatus.DUPLICATE)
        self.processed_ids[env.event_id] = None
        while len(self.processed_ids) > self.DEDUP_CAPACITY:
            self.processed_ids.popitem(last=False)

        if env.seq > self.last_seq:
            self.missing.update(range(self.last_seq + 1, env.seq))
            self.last_seq = env.seq
        else:
            self.missing.discard(env.seq)  # llegó fuera de orden: rellena un hueco
        return IngestResult(IngestStatus.ACCEPTED, tuple(sorted(self.missing)))

    def update_from_heartbeat(self, device_ts: datetime, server_now: datetime, battery: BatteryLevel,
                              battery_policy: LowBatteryPolicy, clock_policy: ClockTrustPolicy,
                              jammed: bool | None = None) -> None:
        self.battery = battery
        offset = device_ts - server_now
        self.clock_drift = ClockDrift(offset, server_now)
        if abs(offset) > clock_policy.max_drift:
            self._events.append(ClockDriftDetected(
                occurred_at=server_now, dispenser_id=self.id, offset_seconds=offset.total_seconds()))
        if jammed is not None:
            self.update_jam(jammed, server_now)
        low = battery_policy.is_low(battery)
        if low and not self.low_battery_alerted:  # disparo por flanco
            self._events.append(BatteryLow(
                occurred_at=server_now, dispenser_id=self.id, patient_id=self.patient_id,
                percent=battery.percent, autonomy_hours=battery.estimated_autonomy.total_seconds() / 3600))
        self.low_battery_alerted = low

    def update_connectivity(self, mode: ConnectivityMode, now: datetime) -> None:
        previous = self.connectivity.mode if self.connectivity else None
        if previous == mode:
            return
        self.connectivity = ConnectivityState(mode, now)
        if mode == ConnectivityMode.OFFLINE:
            self._events.append(DispenserWentOffline(occurred_at=now, dispenser_id=self.id, patient_id=self.patient_id))
        elif previous == ConnectivityMode.OFFLINE and mode == ConnectivityMode.ONLINE:
            self._events.append(DispenserBackOnline(occurred_at=now, dispenser_id=self.id, patient_id=self.patient_id))

    def update_jam(self, jammed: bool, now: datetime) -> None:
        if jammed == self.jammed:
            return
        self.jammed = jammed
        if jammed:
            self._events.append(DispenserJamDetected(
                occurred_at=now, dispenser_id=self.id, patient_id=self.patient_id))

    def record_dispensed(self, occurrence_id: str, now: datetime) -> None:
        self.last_dispensed_occurrence_id = occurrence_id
        self.last_dispensed_at = now

    def pull_events(self) -> list[DomainEvent]:
        events, self._events = self._events, []
        return events
