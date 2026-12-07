from datetime import timedelta

from dosia.prescription.application.use_cases.confirm_dose import ConfirmDoseCommand
from dosia.prescription.domain.dose_occurrence import ConfirmOutcome
from dosia.prescription.domain.value_objects import IntakeSource


def losartan_id(c, clock):
    dose = c.get_current_dose.execute("rosa")
    assert dose and dose.medication_name == "Losartán"
    return dose.id


def test_current_and_next_dose(seeded, clock):
    assert seeded.get_current_dose.execute("rosa").dose_label == "1 pastilla"
    assert seeded.get_next_dose.execute("rosa").medication_name == "Atorvastatina"


def test_offline_sync_flow_has_no_duplicates(seeded, clock):
    oid = losartan_id(seeded, clock)
    taken = clock.now() - timedelta(minutes=2)
    cmd = ConfirmDoseCommand(oid, "conf-1", taken, IntakeSource.APP)
    assert seeded.confirm_dose.execute(cmd).outcome == ConfirmOutcome.CONFIRMED
    # reintentos de la outbox (red inestable): no duplican ni notifican de nuevo
    for _ in range(3):
        assert seeded.confirm_dose.execute(cmd).outcome == ConfirmOutcome.DUPLICATE
    assert len(seeded.notifier.sent) == 1
    assert seeded.get_current_dose.execute("rosa") is None


def test_pull_changes_cursor(seeded, clock):
    changes, cursor = seeded.pull_changes.execute("rosa", 0)
    assert len(changes) >= 6 and cursor > 0       # 72 h x 2 tomas
    again, cursor2 = seeded.pull_changes.execute("rosa", cursor)
    assert again == [] and cursor2 == cursor
    seeded.confirm_dose.execute(ConfirmDoseCommand(losartan_id(seeded, clock), "c", clock.now(), IntakeSource.APP))
    delta, cursor3 = seeded.pull_changes.execute("rosa", cursor)
    assert [d.status for d in delta] == ["TAKEN"] and cursor3 > cursor


def test_mark_missed_and_notify_caregiver(seeded, clock):
    clock.advance(timedelta(hours=3))
    assert seeded.mark_missed.execute() == 1
    assert any("Losartán" in n.message for n in seeded.notifier.sent)


def test_timezone_change_reanchors_future_doses(seeded, clock):
    before = seeded.get_next_dose.execute("rosa")
    seeded.change_time_zone.execute("rosa", "Pacific/Galapagos")  # UTC-6: 14:00 local = 20:00 UTC
    changes, _ = seeded.pull_changes.execute("rosa", 0)
    losartan_future = [d for d in changes if d.medication_name == "Losartán" and d.status == "SCHEDULED"]
    assert losartan_future and all(d.scheduled_at.endswith("T20:00:00.000Z") for d in losartan_future)
    assert any(d.status == "CANCELLED" for d in changes)
    assert before is not None


def test_plan_regeneration_is_idempotent(seeded, clock):
    assert seeded.roll_horizon.execute() == 0
