from __future__ import annotations

from typing import Protocol

from dosia.clinical_advice.domain.model import (
    ActiveIngredient, DraftAdvice, KnowledgeFragment)


class KnowledgeRetrieverPort(Protocol):
    def vocabulary(self) -> dict[str, str]:
        """alias normalizado -> ingrediente canónico (ej. 'advil' -> 'ibuprofeno')."""
    def retrieve(self, query: str, ingredients: list[str], k: int = 6) -> list[KnowledgeFragment]: ...


class KnowledgeIndexPort(Protocol):
    def upsert(self, fragments: list[KnowledgeFragment]) -> int: ...


class LlmPort(Protocol):
    def draft(self, question: str, fragments: list[KnowledgeFragment],
              active: list[str], mentioned: list[str]) -> DraftAdvice:
        """Salida ESTRUCTURADA. El adaptador nunca devuelve texto libre al dominio."""


class ActiveMedicationsPort(Protocol):
    def active_ingredients(self, patient_id: str) -> list[ActiveIngredient]: ...
