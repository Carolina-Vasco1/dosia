"""Gemelo digital del pastillero DOSIA: RTC simulado + cola offline + cliente MQTT.

Uso interactivo:
    python twin.py --host localhost --dispenser disp-1
Comandos: take | heartbeat | offline | online | drift <seg> | battery <%> | status | quit
"""
from __future__ import annotations

import argparse
import json
import uuid
from collections import OrderedDict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

Publish = Callable[[str, str, int], None]


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


class SimulatedRTC:
    """Reloj de hardware: sigue contando sin red ni luz, pero puede derivar respecto al servidor."""

    def __init__(self, start: datetime | None = None, drift: timedelta = timedelta(0)) -> None:
        self._base = start or datetime.now(timezone.utc)
        self._drift = drift
        self._fixed_now: datetime | None = start

    def now(self) -> datetime:
        base = self._fixed_now if self._fixed_now is not None else datetime.now(timezone.utc)
        return base + self._drift

    def set_drift(self, drift: timedelta) -> None:
        self._drift = drift

    def advance(self, delta: timedelta) -> None:  # solo para pruebas con reloj fijo
        if self._fixed_now is not None:
            self._fixed_now += delta


class DigitalTwin:
    HISTORY = 500

    def __init__(self, dispenser_id: str, rtc: SimulatedRTC, publish: Publish,
                 state_file: Path | None = None) -> None:
        self.id = dispenser_id
        self.rtc = rtc
        self._publish = publish
        self.online = True
        self.battery_percent = 100
        self.schedule: list[dict] = []
        self.seq = 0
        self.outbox: list[dict] = []                      # eventos aún no publicados
        self.history: "OrderedDict[int, dict]" = OrderedDict()   # para atender cmd/resend
        self._state_file = state_file
        self._load()

    # --- eventos del dispositivo ------------------------------------------
    def take_dose(self, occurrence_id: str | None = None) -> dict | None:
        """El paciente retira la pastilla. Funciona SIN red: se guarda y se envía después."""
        if occurrence_id is None:
            now = self.rtc.now()
            due = [i for i in self.schedule if not i.get("taken")]
            due.sort(key=lambda i: abs((datetime.fromisoformat(i["scheduled_at"].replace("Z", "+00:00")) - now).total_seconds()))
            if not due:
                return None
            occurrence_id = due[0]["occurrence_id"]
        for item in self.schedule:
            if item["occurrence_id"] == occurrence_id:
                item["taken"] = True
        return self._emit("dose_taken", {"occurrence_id": occurrence_id})

    def heartbeat(self) -> dict:
        autonomy = round(self.battery_percent / 100 * 96, 1)   # 100 % ≈ 4 días
        return self._emit("heartbeat", {"battery_percent": self.battery_percent, "autonomy_hours": autonomy})

    def set_online(self, online: bool) -> None:
        was_offline = not self.online
        self.online = online
        if online and was_offline:
            self.flush()
            self._emit("connectivity", {"mode": "ONLINE"})
        elif not online:
            self.outbox.append(self._build("connectivity", {"mode": "OFFLINE"}))  # se enviará al volver
            self._save()

    # --- mensajes del servidor --------------------------------------------
    def handle_command(self, topic: str, payload: bytes) -> None:
        kind = topic.rsplit("/", 1)[-1]
        body = json.loads(payload)
        if kind == "schedule":
            taken = {i["occurrence_id"] for i in self.schedule if i.get("taken")}
            self.schedule = [{**i, "taken": i["occurrence_id"] in taken} for i in body["items"]]
            self._save()
        elif kind == "resend":
            for s in body["seqs"]:
                if s in self.history:
                    self._send(self.history[s])

    # --- internos ---------------------------------------------------------
    def _build(self, etype: str, data: dict) -> dict:
        self.seq += 1
        ev = {"event_id": str(uuid.uuid4()), "seq": self.seq, "type": etype,
              "device_ts": iso(self.rtc.now()), "data": data}
        self.history[self.seq] = ev
        while len(self.history) > self.HISTORY:
            self.history.popitem(last=False)
        return ev

    def _emit(self, etype: str, data: dict) -> dict:
        ev = self._build(etype, data)
        if self.online:
            self._send(ev) or self.outbox.append(ev)
        else:
            self.outbox.append(ev)
        self._save()
        return ev

    def _send(self, ev: dict) -> bool:
        try:
            self._publish(f"dosia/v1/{self.id}/events/{ev['type']}", json.dumps(ev), 1)
            return True
        except Exception:  # noqa: BLE001 - broker caído: se queda en la outbox
            return False

    def flush(self) -> int:
        sent, pending = 0, []
        for ev in sorted(self.outbox, key=lambda e: e["seq"]):
            if self._send(ev):
                sent += 1
            else:
                pending.append(ev)
        self.outbox = pending
        self._save()
        return sent

    def _save(self) -> None:
        if self._state_file:
            self._state_file.write_text(json.dumps(
                {"seq": self.seq, "outbox": self.outbox, "schedule": self.schedule,
                 "battery": self.battery_percent}))

    def _load(self) -> None:
        if self._state_file and self._state_file.exists():
            s = json.loads(self._state_file.read_text())
            self.seq, self.outbox = s["seq"], s["outbox"]
            self.schedule, self.battery_percent = s["schedule"], s["battery"]


def main() -> None:  # pragma: no cover - requiere broker
    import paho.mqtt.client as mqtt

    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="localhost")
    ap.add_argument("--port", type=int, default=1883)
    ap.add_argument("--dispenser", default="disp-1")
    ap.add_argument("--state", default=".twin_state.json")
    args = ap.parse_args()

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"twin-{args.dispenser}", clean_session=False)
    twin = DigitalTwin(args.dispenser, SimulatedRTC(),
                       lambda t, p, q: client.publish(t, p, qos=q).wait_for_publish(timeout=5),
                       Path(args.state))
    client.on_message = lambda _c, _u, m: twin.handle_command(m.topic, m.payload)
    client.connect(args.host, args.port, keepalive=30)
    client.subscribe(f"dosia/v1/{args.dispenser}/cmd/+", qos=1)
    client.loop_start()
    twin.heartbeat()
    print("Gemelo digital listo. Comandos: take | heartbeat | offline | online | drift <seg> | battery <%> | status | quit")
    while True:
        cmd = input("twin> ").strip().split()
        if not cmd:
            continue
        if cmd[0] == "quit":
            break
        elif cmd[0] == "take":
            print(twin.take_dose())
        elif cmd[0] == "heartbeat":
            print(twin.heartbeat())
        elif cmd[0] == "offline":
            twin.set_online(False); print("sin red: los eventos se guardan en la outbox")
        elif cmd[0] == "online":
            twin.set_online(True); print("red restablecida: outbox enviada")
        elif cmd[0] == "drift":
            twin.rtc.set_drift(timedelta(seconds=float(cmd[1])))
        elif cmd[0] == "battery":
            twin.battery_percent = int(cmd[1])
        elif cmd[0] == "status":
            print({"online": twin.online, "seq": twin.seq, "outbox": len(twin.outbox), "battery": twin.battery_percent})
    client.loop_stop()


if __name__ == "__main__":
    main()
