from __future__ import annotations

from datetime import timedelta

from dosia.prescription.application.dto import DoseDTO
from dosia.prescription.application.ports import DoseOccurrenceRepository
from dosia.prescription.domain.dose_occurrence import OccurrenceStatus
from dosia.shared_kernel.clock import ClockPort


class GetCurrentDose:
    """Pantalla 'Hoy': la toma cuya ventana está abierta ahora (la más antigua)."""

    def __init__(self, repo: DoseOccurrenceRepository, clock: ClockPort) -> None:
        self._repo, self._clock = repo, clock

    def execute(self, patient_id: str) -> DoseDTO | None:
        now = self._clock.now()
        candidates = self._repo.list_between(patient_id, now - timedelta(hours=3), now + timedelta(hours=1))
        open_now = [o for o in candidates
                    if o.status == OccurrenceStatus.SCHEDULED and o.window.contains(now)]
        return DoseDTO.from_domain(open_now[0]) if open_now else None


class GetNextDose:
    """Siguiente toma pendiente (después de la actual)."""

    def __init__(self, repo: DoseOccurrenceRepository, clock: ClockPort) -> None:
        self._repo, self._clock = repo, clock

    def execute(self, patient_id: str) -> DoseDTO | None:
        now = self._clock.now()
        upcoming = [o for o in self._repo.list_between(patient_id, now, now + timedelta(hours=48))
                    if o.status == OccurrenceStatus.SCHEDULED and o.scheduled_at > now]
        return DoseDTO.from_domain(upcoming[0]) if upcoming else None


class PullChanges:
    """Sincronización servidor → cliente (parte bidireccional)."""

    def __init__(self, repo: DoseOccurrenceRepository) -> None:
        self._repo = repo

    def execute(self, patient_id: str, cursor: int = 0) -> tuple[list[DoseDTO], int]:
        changes, new_cursor = self._repo.list_changed_since(patient_id, cursor)
        return [DoseDTO.from_domain(o) for o in changes], new_cursor
