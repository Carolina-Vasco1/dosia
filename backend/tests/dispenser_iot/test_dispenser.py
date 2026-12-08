import json
from datetime import timedelta

from dosia.dispenser_iot.adapters.primary.mqtt_subscriber import parse_envelope
from dosia.shared_kernel.types import iso


def dose_msg(c, clock, event_id, seq, occ_id, device_offset=timedelta(0)):
    return json.dumps({"event_id": event_id, "seq": seq, "type": "dose_taken",
                       "device_ts": iso(clock.now() + device_offset - timedelta(minutes=1)),
                       "data": {"occurrence_id": occ_id}}).encode()


def hb_msg(clock, event_id, seq, pct=80, hours=72, offset=timedelta(0)):
    return json.dumps({"event_id": event_id, "seq": seq, "type": "heartbeat",
                       "device_ts": iso(clock.now() + offset),
                       "data": {"battery_percent": pct, "autonomy_hours": hours}}).encode()


def test_mqtt_qos1_redelivery_is_idempotent(seeded, clock):
    oid = seeded.get_current_dose.execute("rosa").id
    sub = seeded.mqtt_subscriber or __import__(
        "dosia.dispenser_iot.adapters.primary.mqtt_subscriber", fromlist=["x"]).MqttEventSubscriber(
        seeded.ingest_device_event, None)
    topic = "dosia/v1/disp-1/events/dose_taken"
    msg = dose_msg(seeded, clock, "evt-1", 1, oid)
    assert sub.handle_message(topic, msg) and sub.handle_message(topic, msg)  # entrega duplicada
    assert len(seeded.notifier.sent) == 1


def test_device_and_app_converge_on_single_confirmation(seeded, clock):
    from dosia.prescription.application.use_cases.confirm_dose import ConfirmDoseCommand
    from dosia.prescription.domain.value_objects import IntakeSource

    oid = seeded.get_current_dose.execute("rosa").id
    seeded.confirm_dose.execute(ConfirmDoseCommand(oid, "app-1", clock.now() - timedelta(minutes=1), IntakeSource.APP))
    seeded.ingest_device_event.execute(parse_envelope("dosia/v1/disp-1/events/dose_taken",
                                                      dose_msg(seeded, clock, "dev-1", 1, oid)))
    occ = seeded.occurrences.get(oid)
    assert len(occ.confirmations) == 2 and occ.status.value == "TAKEN"


def test_sequence_gap_requests_resend(seeded, clock):
    seeded.ingest_device_event.execute(parse_envelope("dosia/v1/disp-1/events/heartbeat", hb_msg(clock, "e1", 1)))
    seeded.ingest_device_event.execute(parse_envelope("dosia/v1/disp-1/events/heartbeat", hb_msg(clock, "e4", 4)))
    assert seeded.gateway.resends[-1] == ("disp-1", [2, 3])


def test_heartbeat_updates_pillbox_and_low_battery_alert(seeded, clock):
    seeded.ingest_device_event.execute(parse_envelope("dosia/v1/disp-1/events/heartbeat", hb_msg(clock, "e1", 1, 90, 72)))
    status = seeded.get_dispenser_status.execute("rosa")
    assert status.autonomy_days == 3.0 and status.pending_today == 2 and status.message == "Todo está bien"
    seeded.ingest_device_event.execute(parse_envelope("dosia/v1/disp-1/events/heartbeat", hb_msg(clock, "e2", 2, 10, 6)))
    assert any("Batería baja" in n.message for n in seeded.notifier.sent)


def test_clock_drift_corrects_device_timestamp(seeded, clock):
    oid = seeded.get_current_dose.execute("rosa").id
    # el RTC del pastillero se adelantó 10 min tras un corte de luz
    seeded.ingest_device_event.execute(parse_envelope(
        "dosia/v1/disp-1/events/heartbeat", hb_msg(clock, "h1", 1, offset=timedelta(minutes=10))))
    seeded.ingest_device_event.execute(parse_envelope(
        "dosia/v1/disp-1/events/dose_taken", dose_msg(seeded, clock, "d1", 2, oid, device_offset=timedelta(minutes=10))))
    occ = seeded.occurrences.get(oid)
    assert abs((occ.taken_at - (clock.now() - timedelta(minutes=1))).total_seconds()) < 1


def test_poison_message_is_dropped(seeded):
    from dosia.dispenser_iot.adapters.primary.mqtt_subscriber import MqttEventSubscriber
    sub = MqttEventSubscriber(seeded.ingest_device_event, None)
    assert sub.handle_message("dosia/v1/disp-1/events/heartbeat", b"{no es json") is False
    assert sub.handle_message("otro/topic", b"{}") is False


def test_dispenser_jam_updates_status_and_notifies_caregiver(seeded, clock):
    from dosia.dispenser_iot.adapters.primary.mqtt_subscriber import MqttEventSubscriber

    subscriber = seeded.mqtt_subscriber or MqttEventSubscriber(seeded.ingest_device_event, None)
    jam = json.dumps({
        "event_id": "jam-1",
        "seq": 1,
        "type": "jam_detected",
        "device_ts": iso(clock.now()),
        "data": {},
    }).encode()
    assert subscriber.handle_message("dosia/v1/disp-1/events/jam_detected", jam)
    status = seeded.get_dispenser_status.execute("rosa")
    assert status.jammed is True
    assert "Atasco" in status.message
    assert any("atasco" in notification.message for notification in seeded.notifier.sent)


def test_dispensed_event_does_not_confirm_dose(seeded, clock):
    occurrence_id = seeded.get_current_dose.execute("rosa").id
    dispensed = json.dumps({
        "event_id": "dispensed-1",
        "seq": 1,
        "type": "dose_dispensed",
        "device_ts": iso(clock.now()),
        "data": {"occurrence_id": occurrence_id},
    }).encode()
    envelope = parse_envelope("dosia/v1/disp-1/events/dose_dispensed", dispensed)

    seeded.ingest_device_event.execute(envelope)

    assert seeded.occurrences.get(occurrence_id).status.value == "SCHEDULED"
    assert seeded.dispensers.get("disp-1").last_dispensed_occurrence_id == occurrence_id
