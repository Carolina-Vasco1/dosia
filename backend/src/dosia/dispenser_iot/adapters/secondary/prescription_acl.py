"""Anti-Corruption Layer DispenserIoT -> Prescription.
Traduce el vocabulario del dispositivo ('dose_taken') al de Prescription (ConfirmDose)."""
from __future__ import annotations

from datetime import datetime, timedelta

from dosia.dispenser_iot.application.ports import ScheduledItem
from dosia.prescription.application.ports import DoseOccurrenceRepository, TreatmentPlanRepository
from dosia.prescription.application.use_cases.confirm_dose import ConfirmDose, ConfirmDoseCommand
from dosia.prescription.domain.dose_occurrence import OccurrenceStatus
from dosia.prescription.domain.value_objects import IntakeSource
from dosia.shared_kernel.clock import ClockPort


class PrescriptionDoseConfirmationAdapter:
    def __init__(self, confirm_dose: ConfirmDose) -> None:
        self._confirm = confirm_dose

    def confirm(self, occurrence_id: str, confirmation_id: str, taken_at: datetime) -> None:
        self._confirm.execute(ConfirmDoseCommand(occurrence_id, confirmation_id, taken_at, IntakeSource.DEVICE))


class PrescriptionReadAdapter:
    def __init__(self, occurrences: DoseOccurrenceRepository, plans: TreatmentPlanRepository,
                 clock: ClockPort) -> None:
        self._occ, self._plans, self._clock = occurrences, plans, clock

    def pending_today(self, patient_id: str) -> int:
        plan = self._plans.get(patient_id)
        if plan is None:
            return 0
        now = self._clock.now()
        local_now = now.astimezone(plan.zone.zone)
        midnight = (local_now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        end = midnight.astimezone(now.tzinfo)
        return sum(1 for o in self._occ.list_between(patient_id, now, end) if o.status == OccurrenceStatus.SCHEDULED)

    def upcoming(self, patient_id: str, hours: int = 72) -> list[ScheduledItem]:
        now = self._clock.now()
        return [ScheduledItem(o.id.value, o.scheduled_at, o.medication_name, o.dose_label)
                for o in self._occ.list_between(patient_id, now, now + timedelta(hours=hours))
                if o.status == OccurrenceStatus.SCHEDULED]
