from __future__ import annotations

import logging
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, HTTPException, Request, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field, ValidationError

from dosia.dispenser_iot.domain.model import ConnectivityMode, DeviceEventEnvelope
from dosia.prescription.application.errors import OccurrenceNotFound
from dosia.shared_kernel.errors import DomainError

router = APIRouter(tags=["dispenser"])
log = logging.getLogger("dosia.dispenser.websocket")


class DispenserBody(BaseModel):
    dispenser_id: str


class TwinEvent(BaseModel):
    type: Literal["DOSE_DISPENSED", "DOSE_TAKEN", "JAM_DETECTED", "TELEMETRY_HEARTBEAT"]
    event_id: str = Field(min_length=1, max_length=100)
    seq: int = Field(gt=0)
    device_ts: datetime
    occurrence_id: str | None = None
    battery_percent: int | None = Field(default=None, ge=0, le=100)
    autonomy_hours: float | None = Field(default=None, ge=0)
    jammed: bool | None = None


@router.post("/patients/{patient_id}/dispenser", status_code=201)
def register_dispenser(patient_id: str, body: DispenserBody, request: Request):
    try:
        request.app.state.container.register_dispenser.execute(body.dispenser_id, patient_id)
    except DomainError as exc:
        raise HTTPException(422, str(exc))
    return {"ok": True}


@router.get("/patients/{patient_id}/pillbox")
def pillbox(patient_id: str, request: Request):
    return request.app.state.container.get_dispenser_status.execute(patient_id).__dict__


@router.websocket("/ws/dispenser/{device_id}")
async def dispenser_twin_socket(websocket: WebSocket, device_id: str):
    container = websocket.app.state.container
    dispenser = container.dispensers.get(device_id)
    if dispenser is None:
        await websocket.close(code=4404, reason="Dispenser is not registered")
        return

    hub = container.websocket_hub
    await hub.connect(device_id, websocket)
    try:
        dispenser.update_connectivity(ConnectivityMode.ONLINE, container.clock.now())
        container.dispensers.save(dispenser)
        container.bus.publish(dispenser.pull_events())
        await hub.send_ping(device_id, container.clock.now(), dispenser.last_seq)
        await hub.sync_device(
            device_id, container.dispensers, container.prescription_reader, container.clock.now())
        while True:
            try:
                body = TwinEvent.model_validate(await websocket.receive_json())
            except (ValidationError, ValueError) as exc:
                log.warning("Invalid WebSocket event from %s: %s", device_id, exc)
                await websocket.close(code=1008, reason="Invalid event")
                break

            if body.device_ts.tzinfo is None:
                await websocket.close(code=1008, reason="device_ts must include a timezone")
                break

            if body.type in {"DOSE_DISPENSED", "DOSE_TAKEN"}:
                if not body.occurrence_id:
                    await websocket.close(code=1008, reason="occurrence_id is required")
                    break
                occurrence = container.occurrences.get(body.occurrence_id)
                if occurrence is None or occurrence.patient_id != dispenser.patient_id:
                    await websocket.close(code=1008, reason="Dose does not belong to this dispenser")
                    break
                if body.type == "DOSE_DISPENSED" and occurrence.status.value != "SCHEDULED":
                    await websocket.close(code=1008, reason="Dose is not scheduled")
                    break

            data: dict = {}
            event_type = {
                "DOSE_DISPENSED": "dose_dispensed",
                "DOSE_TAKEN": "dose_taken",
                "JAM_DETECTED": "jam_detected",
                "TELEMETRY_HEARTBEAT": "heartbeat",
            }[body.type]
            if body.occurrence_id:
                data["occurrence_id"] = body.occurrence_id
            if body.type == "TELEMETRY_HEARTBEAT":
                if body.battery_percent is None or body.autonomy_hours is None:
                    await websocket.close(code=1008, reason="Heartbeat battery telemetry is required")
                    break
                data.update({
                    "battery_percent": body.battery_percent,
                    "autonomy_hours": body.autonomy_hours,
                    "jammed": body.jammed,
                })

            try:
                container.ingest_device_event.execute(DeviceEventEnvelope(
                    event_id=body.event_id,
                    dispenser_id=device_id,
                    seq=body.seq,
                    device_ts=body.device_ts,
                    type=event_type,
                    data=data,
                ))
            except DomainError as exc:
                log.warning("Rejected WebSocket event from %s: %s", device_id, exc)
                await websocket.close(code=1008, reason="Event rejected")
                break
            except OccurrenceNotFound as exc:
                log.warning("Rejected WebSocket dose event from %s: %s", device_id, exc)
                await websocket.close(code=1008, reason="Dose event rejected")
                break
    except WebSocketDisconnect:
        pass
    finally:
        if hub.disconnect(device_id, websocket):
            current = container.dispensers.get(device_id)
            if current is not None:
                current.update_connectivity(ConnectivityMode.OFFLINE, container.clock.now())
                container.dispensers.save(current)
                container.bus.publish(current.pull_events())
