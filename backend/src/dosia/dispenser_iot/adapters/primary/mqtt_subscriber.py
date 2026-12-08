"""Primary/Driving adapter MQTT (y ACL): payload crudo del firmware -> comando de dominio.

Topics (QoS 1, sesión persistente):
  dosia/v1/{dispenser_id}/events/{type}   dispositivo -> servidor
  dosia/v1/{dispenser_id}/cmd/schedule    servidor -> dispositivo (retenido)
  dosia/v1/{dispenser_id}/cmd/resend      servidor -> dispositivo
"""
from __future__ import annotations

import json
import logging
from datetime import datetime

from dosia.dispenser_iot.application.use_cases.dispenser import IngestDeviceEvent
from dosia.dispenser_iot.domain.model import DeviceEventEnvelope
from dosia.shared_kernel.errors import DomainError
from dosia.shared_kernel.types import parse_instant

log = logging.getLogger("dosia.mqtt")
EVENT_TOPIC_FILTER = "dosia/v1/+/events/+"
VALID_TYPES = {"dose_dispensed", "dose_taken", "jam_detected", "heartbeat", "connectivity"}


class InvalidDeviceMessage(ValueError):
    pass


def parse_envelope(topic: str, payload: bytes) -> DeviceEventEnvelope:
    parts = topic.split("/")
    if len(parts) != 5 or parts[:2] != ["dosia", "v1"] or parts[3] != "events":
        raise InvalidDeviceMessage(f"Topic inesperado: {topic}")
    dispenser_id, topic_type = parts[2], parts[4]
    try:
        raw = json.loads(payload)
        etype = raw.get("type", topic_type)
        if etype not in VALID_TYPES or etype != topic_type:
            raise InvalidDeviceMessage(f"Tipo inválido: {etype}")
        device_ts: datetime = parse_instant(raw["device_ts"])
        return DeviceEventEnvelope(
            event_id=str(raw["event_id"]), dispenser_id=dispenser_id, seq=int(raw["seq"]),
            device_ts=device_ts, type=etype, data=dict(raw.get("data", {})))
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise InvalidDeviceMessage(str(exc)) from exc


class MqttEventSubscriber:
    def __init__(self, ingest: IngestDeviceEvent, client) -> None:
        self._ingest = ingest
        self._client = client

    def start(self) -> None:
        self._client.on_message = lambda _c, _u, msg: self.handle_message(msg.topic, msg.payload)
        self._client.subscribe(EVENT_TOPIC_FILTER, qos=1)

    def handle_message(self, topic: str, payload: bytes) -> bool:
        """Devuelve True si se procesó. Los mensajes venenosos se descartan (no se reintentan)."""
        try:
            self._ingest.execute(parse_envelope(topic, payload))
            return True
        except InvalidDeviceMessage as exc:
            log.warning("Mensaje MQTT descartado (%s): %s", topic, exc)
        except DomainError as exc:
            log.warning("Evento rechazado por el dominio (%s): %s", topic, exc)
        except Exception:  # noqa: BLE001 - un fallo no debe matar el hilo del cliente MQTT
            log.exception("Error procesando %s", topic)
        return False
