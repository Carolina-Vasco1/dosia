from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta

from dosia.dispenser_iot.application.ports import (
    DeviceGatewayPort, DispenserRepository, DoseConfirmationPort, PrescriptionReadPort)
from dosia.dispenser_iot.domain.model import (
    BatteryLevel, ClockTrustPolicy, ConnectivityMode, DeviceEventEnvelope, Dispenser,
    IngestStatus, LowBatteryPolicy)
from dosia.shared_kernel.clock import ClockPort
from dosia.shared_kernel.errors import DomainError
from dosia.shared_kernel.events import EventPublisher


class UnknownDispenser(DomainError):
    pass


class RegisterDispenser:
    def __init__(self, repo: DispenserRepository) -> None:
        self._repo = repo

    def execute(self, dispenser_id: str, patient_id: str) -> Dispenser:
        if self._repo.get(dispenser_id):
            raise DomainError("Dispensador ya registrado")
        d = Dispenser(dispenser_id, patient_id)
        self._repo.save(d)
        return d


class IngestDeviceEvent:
    """Input Port alimentado por MQTT. Delega la confirmación en Prescription (misma regla que la app)."""

    def __init__(self, repo: DispenserRepository, confirmations: DoseConfirmationPort,
                 gateway: DeviceGatewayPort, publisher: EventPublisher, clock: ClockPort,
                 battery_policy: LowBatteryPolicy | None = None,
                 clock_policy: ClockTrustPolicy | None = None) -> None:
        self._repo, self._confirm, self._gateway = repo, confirmations, gateway
        self._pub, self._clock = publisher, clock
        self._battery_policy = battery_policy or LowBatteryPolicy()
        self._clock_policy = clock_policy or ClockTrustPolicy()

    def execute(self, env: DeviceEventEnvelope) -> IngestStatusResult:
        dispenser = self._repo.get(env.dispenser_id)
        if dispenser is None:
            raise UnknownDispenser(env.dispenser_id)
        now = self._clock.now()

        result = dispenser.register_event(env)
        if result.status == IngestStatus.DUPLICATE:
            return IngestStatusResult(IngestStatus.DUPLICATE, False)

        corrected = False
        if env.type == "dose_taken":
            taken_at, corrected = self._clock_policy.correct(env.device_ts, dispenser.clock_drift)
            # Si el servidor falla aquí, el evento NO se marca procesado (no se guardó el dispensador)
            # y el reintento de MQTT QoS 1 es seguro porque confirmation_id = event_id.
            self._confirm.confirm(env.data["occurrence_id"], env.event_id, taken_at)
        elif env.type == "heartbeat":
            dispenser.update_from_heartbeat(
                env.device_ts, now,
                BatteryLevel(int(env.data["battery_percent"]),
                             timedelta(hours=float(env.data["autonomy_hours"]))),
                self._battery_policy, self._clock_policy, env.data.get("jammed"))
        elif env.type == "dose_dispensed":
            occurrence_id = str(env.data.get("occurrence_id", "")).strip()
            if not occurrence_id:
                raise DomainError("El evento de dispensación requiere occurrence_id")
            dispenser.record_dispensed(occurrence_id, now)
        elif env.type == "jam_detected":
            dispenser.update_jam(True, now)
        elif env.type == "connectivity":
            dispenser.update_connectivity(ConnectivityMode(env.data["mode"]), now)

        self._repo.save(dispenser)
        self._pub.publish(dispenser.pull_events())
        if result.missing_seqs:
            self._gateway.request_resend(dispenser.id, list(result.missing_seqs))
        return IngestStatusResult(IngestStatus.ACCEPTED, corrected)


@dataclass(frozen=True)
class IngestStatusResult:
    status: IngestStatus
    clock_corrected: bool


class PublishScheduleToDevice:
    """Empuja las próximas 72 h al dispensador (mensaje retenido) para que opere sin servidor."""

    def __init__(self, repo: DispenserRepository, prescriptions: PrescriptionReadPort,
                 gateway: DeviceGatewayPort) -> None:
        self._repo, self._rx, self._gateway = repo, prescriptions, gateway

    def execute(self, patient_id: str) -> bool:
        d = self._repo.get_by_patient(patient_id)
        if d is None:
            return False
        self._gateway.publish_schedule(d.id, self._rx.upcoming(patient_id))
        return True


@dataclass(frozen=True)
class PillboxStatus:
    message: str
    battery_percent: int | None
    autonomy_days: float | None
    pending_today: int
    connectivity: str
    offline_notice: bool
    clock_drift_seconds: float | None
    jammed: bool = False


class GetDispenserStatus:
    def __init__(self, repo: DispenserRepository, prescriptions: PrescriptionReadPort) -> None:
        self._repo, self._rx = repo, prescriptions

    def execute(self, patient_id: str) -> PillboxStatus:
        d = self._repo.get_by_patient(patient_id)
        pending = self._rx.pending_today(patient_id)
        if d is None:
            return PillboxStatus("Aún no hay un pastillero vinculado.", None, None, pending, "UNKNOWN", False, None)
        mode = d.connectivity.mode if d.connectivity else ConnectivityMode.ONLINE
        low = d.low_battery_alerted
        if d.jammed:
            message = "Atasco detectado en el pastillero."
        elif low:
            message = "Revisa la batería de tu pastillero."
        elif mode != ConnectivityMode.ONLINE:
            message = "Pastillero desconectado."
        else:
            message = "Todo está bien"
        return PillboxStatus(
            message=message,
            battery_percent=d.battery.percent if d.battery else None,
            autonomy_days=round(d.battery.estimated_autonomy.total_seconds() / 86400, 1) if d.battery else None,
            pending_today=pending, connectivity=mode.value,
            offline_notice=mode != ConnectivityMode.ONLINE,
            clock_drift_seconds=d.clock_drift.offset.total_seconds() if d.clock_drift else None,
            jammed=d.jammed)
