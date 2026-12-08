"""WebSocket delivery adapter for the browser-based dispenser twin."""
from __future__ import annotations

from datetime import datetime

from fastapi import WebSocket

from dosia.dispenser_iot.application.ports import DispenserRepository, PrescriptionReadPort
from dosia.shared_kernel.types import iso


class DispenserWebSocketHub:
    def __init__(self) -> None:
        self._clients: dict[str, WebSocket] = {}

    async def connect(self, dispenser_id: str, socket: WebSocket) -> None:
        previous = self._clients.get(dispenser_id)
        if previous is not None:
            await previous.close(code=1012, reason="Replaced by a newer twin connection")
        await socket.accept()
        self._clients[dispenser_id] = socket

    def disconnect(self, dispenser_id: str, socket: WebSocket) -> bool:
        if self._clients.get(dispenser_id) is socket:
            del self._clients[dispenser_id]
            return True
        return False

    async def send_ping(self, dispenser_id: str, now: datetime, last_received_seq: int = 0) -> None:
        socket = self._clients.get(dispenser_id)
        if socket is not None:
            await socket.send_json({
                "type": "PING",
                "server_ts": iso(now),
                "last_received_seq": last_received_seq,
            })

    async def send_all_pings(self, dispensers: DispenserRepository, now: datetime) -> None:
        for dispenser_id in tuple(self._clients):
            device = dispensers.get(dispenser_id)
            if device is not None:
                await self.send_ping(dispenser_id, now, device.last_seq)

    async def sync_device(
        self,
        dispenser_id: str,
        dispensers: DispenserRepository,
        prescriptions: PrescriptionReadPort,
        now: datetime,
    ) -> None:
        socket = self._clients.get(dispenser_id)
        device = dispensers.get(dispenser_id)
        if socket is None or device is None:
            return
        items = prescriptions.upcoming(device.patient_id)
        await socket.send_json({
            "type": "DISPENSE_DOSE",
            "action": "SCHEDULE",
            "server_ts": iso(now),
            "items": [
                {
                    "occurrence_id": item.occurrence_id,
                    "scheduled_at": iso(item.scheduled_at),
                    "medication_name": item.medication_name,
                    "dose_label": item.dose_label,
                }
                for item in items
            ],
        })

    async def sync_patient(
        self,
        patient_id: str,
        dispensers: DispenserRepository,
        prescriptions: PrescriptionReadPort,
        now: datetime,
    ) -> None:
        device = dispensers.get_by_patient(patient_id)
        if device is not None:
            await self.sync_device(device.id, dispensers, prescriptions, now)

    async def sync_all(
        self,
        dispensers: DispenserRepository,
        prescriptions: PrescriptionReadPort,
        now: datetime,
    ) -> None:
        for dispenser_id in tuple(self._clients):
            await self.sync_device(dispenser_id, dispensers, prescriptions, now)
