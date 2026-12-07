from __future__ import annotations

from datetime import datetime, timezone

import pytest

from dosia.bootstrap.container import Container
from dosia.bootstrap.settings import Settings
from dosia.shared_kernel.clock import FixedClock

# 2026-12-02 14:00 en Guayaquil (UTC-5) = 19:00 UTC
NOW = datetime(2026, 12, 2, 19, 0, tzinfo=timezone.utc)


@pytest.fixture
def clock():
    return FixedClock(NOW)


@pytest.fixture
def container(clock):
    return Container(Settings(db_path=":memory:", background_jobs=False), clock=clock)


@pytest.fixture
def seeded(container):
    """Rosa con Losartán 14:00 y Atorvastatina 20:00 (hora de Guayaquil) + pastillero + cuidador."""
    from datetime import date, time
    from decimal import Decimal

    from dosia.identity_access.domain.model import CarePermission
    from dosia.prescription.application.use_cases.treatment_plan import PrescriptionInput, SaveTreatmentPlanCommand
    from dosia.prescription.domain.value_objects import DoseUnit

    c = container
    c.register_patient.execute("rosa", "Rosa", "America/Guayaquil")
    c.link_caregiver.execute("rosa", "hija", "Hija de Rosa", {CarePermission.RECEIVE_ALERTS})
    c.register_dispenser.execute("disp-1", "rosa")
    c.save_treatment_plan.execute(SaveTreatmentPlanCommand("rosa", "America/Guayaquil", (
        PrescriptionInput("rx-losartan", "Losartán", "losartan", Decimal("1"), DoseUnit.TABLET,
                          (time(14, 0),), date(2026, 12, 1)),
        PrescriptionInput("rx-atorva", "Atorvastatina", "atorvastatina", Decimal("1"), DoseUnit.TABLET,
                          (time(20, 0),), date(2026, 12, 1)),
    )))
    return c
