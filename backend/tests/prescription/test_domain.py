from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal

import pytest

from dosia.prescription.domain.dose_occurrence import (
    Confirmation, ConfirmOutcome, DoseOccurrence, OccurrenceStatus)
from dosia.prescription.domain.errors import FutureTakenAtError
from dosia.prescription.domain.policies import Timeliness
from dosia.prescription.domain.value_objects import (
    DoseOccurrenceId, DoseRegimen, DoseUnit, IntakeSource, IntakeWindow, MedicationId, Schedule)
from dosia.shared_kernel.types import IanaTimeZone

UTC = timezone.utc
SCHEDULED = datetime(2026, 12, 2, 19, 0, tzinfo=UTC)


def make_occ() -> DoseOccurrence:
    return DoseOccurrence(
        id=DoseOccurrenceId.make("rx", SCHEDULED), patient_id="rosa", prescription_id="rx",
        medication_name="Losartán", dose_label="1 pastilla", scheduled_at=SCHEDULED,
        window=IntakeWindow.around(SCHEDULED))


def conf(cid, taken_at, source=IntakeSource.APP):
    return Confirmation(cid, source, taken_at)


def test_schedule_uses_local_time_and_stores_utc():
    s = Schedule((time(14, 0),), IanaTimeZone("America/Guayaquil"), date(2026, 12, 1))
    got = s.instants_between(datetime(2026, 12, 2, 0, 0, tzinfo=UTC), datetime(2026, 12, 3, 0, 0, tzinfo=UTC))
    assert got == [datetime(2026, 12, 2, 19, 0, tzinfo=UTC)]


def test_same_local_time_different_zone_gives_different_instant():
    gal = Schedule((time(14, 0),), IanaTimeZone("Pacific/Galapagos"), date(2026, 12, 1))  # UTC-6
    got = gal.instants_between(datetime(2026, 12, 2, 0, 0, tzinfo=UTC), datetime(2026, 12, 3, 0, 0, tzinfo=UTC))
    assert got == [datetime(2026, 12, 2, 20, 0, tzinfo=UTC)]


def test_occurrence_id_is_deterministic():
    assert DoseOccurrenceId.make("rx", SCHEDULED) == DoseOccurrenceId.make("rx", SCHEDULED)
    assert DoseOccurrenceId.make("rx", SCHEDULED) != DoseOccurrenceId.make("rx2", SCHEDULED)


def test_confirm_is_idempotent_for_same_confirmation_id():
    occ = make_occ()
    now = SCHEDULED + timedelta(minutes=5)
    assert occ.confirm(conf("c1", now), now) == ConfirmOutcome.CONFIRMED
    assert occ.confirm(conf("c1", now), now) == ConfirmOutcome.DUPLICATE
    assert len(occ.confirmations) == 1
    assert len([e for e in occ.pull_events()]) == 1


def test_two_sources_first_real_intake_wins():
    occ = make_occ()
    now = SCHEDULED + timedelta(minutes=30)
    occ.confirm(conf("app", SCHEDULED + timedelta(minutes=20)), now)
    outcome = occ.confirm(conf("dev", SCHEDULED + timedelta(minutes=10), IntakeSource.DEVICE), now)
    assert outcome == ConfirmOutcome.MERGED
    assert occ.taken_at == SCHEDULED + timedelta(minutes=10)
    assert {c.source for c in occ.confirmations} == {IntakeSource.APP, IntakeSource.DEVICE}


def test_late_confirmation_is_accepted_and_flagged():
    occ = make_occ()
    now = SCHEDULED + timedelta(hours=5)
    occ.mark_missed(now)
    assert occ.status == OccurrenceStatus.MISSED
    occ.confirm(conf("late", SCHEDULED + timedelta(hours=4)), now)
    assert occ.status == OccurrenceStatus.TAKEN and occ.timeliness == Timeliness.LATE


def test_offline_confirmation_synced_after_missed_is_on_time():
    """Rosa tomó la pastilla a tiempo sin internet; el servidor ya la marcó MISSED; al sincronizar
    la puntualidad se mide con la hora REAL de la toma, no con la de llegada."""
    occ = make_occ()
    occ.mark_missed(SCHEDULED + timedelta(hours=3))
    occ.confirm(conf("c", SCHEDULED + timedelta(minutes=10)), SCHEDULED + timedelta(hours=3, minutes=1))
    assert occ.timeliness == Timeliness.ON_TIME


def test_future_taken_at_rejected():
    with pytest.raises(FutureTakenAtError):
        make_occ().confirm(conf("c", SCHEDULED + timedelta(hours=2)), SCHEDULED)


def test_regimen_label_plural():
    r = DoseRegimen(MedicationId("m"), "X", "x", Decimal("2"), DoseUnit.TABLET)
    assert r.label == "2 pastillas"
