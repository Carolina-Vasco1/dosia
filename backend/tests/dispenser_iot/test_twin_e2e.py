"""Gemelo digital -> (MQTT simulado) -> suscriptor -> dominio, sin broker real."""
import sys
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "device_twin"))
from twin import DigitalTwin, SimulatedRTC  # noqa: E402

from dosia.dispenser_iot.adapters.primary.mqtt_subscriber import MqttEventSubscriber  # noqa: E402


def build(seeded, clock):
    sub = MqttEventSubscriber(seeded.ingest_device_event, None)
    broker_up = {"value": True}
    delivered = []

    def publish(topic, payload, qos):
        if not broker_up["value"]:
            raise ConnectionError("broker caído")
        delivered.append((topic, payload))
        sub.handle_message(topic, payload.encode())
        if qos == 1:               # QoS 1 = al menos una vez: simulamos una redelivery
            sub.handle_message(topic, payload.encode())

    twin = DigitalTwin("disp-1", SimulatedRTC(start=clock.now()), publish)
    return twin, broker_up, delivered


def test_power_cut_offline_dose_then_sync(seeded, clock):
    twin, _, delivered = build(seeded, clock)
    schedule = seeded.gateway.schedules["disp-1"]
    twin.handle_command("dosia/v1/disp-1/cmd/schedule", __import__("json").dumps({"items": [
        {"occurrence_id": i.occurrence_id, "scheduled_at": i.scheduled_at.isoformat()} for i in schedule]}).encode())
    assert schedule  # el servidor empujó el horario al registrar el plan

    twin.heartbeat()
    twin.set_online(False)                       # se va la luz / internet
    twin.rtc.advance(timedelta(minutes=2))
    twin.take_dose()                             # Rosa toma Losartán sin red
    assert twin.outbox and not any("dose_taken" in t for t, _ in delivered)

    clock.advance(timedelta(minutes=5))
    twin.set_online(True)                        # vuelve la red: se drena la outbox
    assert not twin.outbox
    occ_taken = [o for o in seeded.pull_changes.execute("rosa", 0)[0] if o.status == "TAKEN"]
    assert len(occ_taken) == 1                   # QoS1 duplicado => una sola confirmación
    status = seeded.get_dispenser_status.execute("rosa")
    assert status.connectivity == "ONLINE"
    assert sum("tomó Losartán" in note.message for note in seeded.notifier.sent) == 1


def test_resend_command_fills_gap(seeded, clock):
    twin, broker_up, _ = build(seeded, clock)
    twin.heartbeat()                             # seq 1
    broker_up["value"] = False
    twin.heartbeat()                             # seq 2 (se pierde en la outbox)
    twin.outbox.clear()                          # simulamos pérdida real del mensaje
    broker_up["value"] = True
    twin.heartbeat()                             # seq 3 => el servidor detecta hueco {2}
    assert seeded.gateway.resends[-1] == ("disp-1", [2])
    twin.handle_command("dosia/v1/disp-1/cmd/resend", b'{"seqs": [2]}')
    assert seeded.dispensers.get("disp-1").missing == set()
