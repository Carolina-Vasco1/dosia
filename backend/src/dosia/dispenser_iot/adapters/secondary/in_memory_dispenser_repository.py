from __future__ import annotations

import copy

from dosia.dispenser_iot.domain.model import Dispenser


class InMemoryDispenserRepository:
    def __init__(self) -> None:
        self._data: dict[str, Dispenser] = {}

    def get(self, dispenser_id: str) -> Dispenser | None:
        d = self._data.get(dispenser_id)
        return copy.deepcopy(d) if d else None  # copia: un fallo a mitad no deja estado a medias

    def get_by_patient(self, patient_id: str) -> Dispenser | None:
        d = next((d for d in self._data.values() if d.patient_id == patient_id), None)
        return copy.deepcopy(d) if d else None

    def save(self, dispenser: Dispenser) -> None:
        self._data[dispenser.id] = copy.deepcopy(dispenser)
