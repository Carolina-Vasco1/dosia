from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from dosia.prescription.application.dto import DoseDTO
from dosia.prescription.application.errors import ConcurrencyError, OccurrenceNotFound
from dosia.prescription.application.ports import DoseOccurrenceRepository
from dosia.prescription.domain.dose_occurrence import Confirmation, ConfirmOutcome
from dosia.prescription.domain.policies import ConfirmationWindowPolicy, ConflictResolutionPolicy
from dosia.prescription.domain.value_objects import IntakeSource
from dosia.shared_kernel.clock import ClockPort
from dosia.shared_kernel.events import EventPublisher


@dataclass(frozen=True)
class ConfirmDoseCommand:
    occurrence_id: str
    confirmation_id: str
    taken_at: datetime
    source: IntakeSource


@dataclass(frozen=True)
class ConfirmDoseResult:
    outcome: ConfirmOutcome
    dose: DoseDTO


class ConfirmDose:
    """Input Port. Mismo caso de uso para app, sincronización HTTP y dispositivo MQTT."""

    MAX_RETRIES = 3

    def __init__(self, repo: DoseOccurrenceRepository, publisher: EventPublisher,
                 clock: ClockPort, window_policy: ConfirmationWindowPolicy | None = None,
                 resolver: ConflictResolutionPolicy | None = None) -> None:
        self._repo, self._publisher, self._clock = repo, publisher, clock
        self._window = window_policy or ConfirmationWindowPolicy()
        self._resolver = resolver or ConflictResolutionPolicy()

    def execute(self, cmd: ConfirmDoseCommand) -> ConfirmDoseResult:
        for attempt in range(self.MAX_RETRIES):
            occ = self._repo.get(cmd.occurrence_id)
            if occ is None:
                raise OccurrenceNotFound(cmd.occurrence_id)
            outcome = occ.confirm(
                Confirmation(cmd.confirmation_id, cmd.source, cmd.taken_at),
                now=self._clock.now(), window_policy=self._window, resolver=self._resolver)
            if outcome == ConfirmOutcome.DUPLICATE:
                return ConfirmDoseResult(outcome, DoseDTO.from_domain(occ))
            try:
                self._repo.save(occ)
            except ConcurrencyError:
                if attempt == self.MAX_RETRIES - 1:
                    raise
                continue
            self._publisher.publish(occ.pull_events())
            return ConfirmDoseResult(outcome, DoseDTO.from_domain(occ))
        raise ConcurrencyError(cmd.occurrence_id)  # pragma: no cover
