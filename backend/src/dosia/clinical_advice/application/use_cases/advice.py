from __future__ import annotations

from dataclasses import dataclass

from dosia.clinical_advice.application.ports import (
    ActiveMedicationsPort, KnowledgeIndexPort, KnowledgeRetrieverPort, LlmPort)
from dosia.clinical_advice.domain.model import (
    AdviceComposer, AdviceWithheld, ClinicalAdvice, InteractionWarningRaised, KnowledgeFragment,
    Severity, normalize)
from dosia.shared_kernel.clock import ClockPort
from dosia.shared_kernel.events import EventPublisher


def extract_ingredients(text: str, vocabulary: dict[str, str]) -> list[str]:
    tokens = set(normalize(text).replace("?", " ").replace(",", " ").replace(".", " ").split())
    found = {canon for alias, canon in vocabulary.items() if alias in tokens}
    return sorted(found)


@dataclass(frozen=True)
class WarningDTO:
    ingredients: list[str]
    severity: str
    text: str
    sources: list[str]


@dataclass(frozen=True)
class AdviceDTO:
    answer: str
    warnings: list[WarningDTO]
    disclaimer: str
    withheld: bool

    @classmethod
    def from_domain(cls, a: ClinicalAdvice) -> "AdviceDTO":
        return cls(a.answer_text,
                   [WarningDTO(list(w.ingredients), w.severity.name, w.plain_language_text,
                               [f"{c.source} ({c.fragment_id})" for c in w.citations])
                    for w in a.warnings], a.disclaimer, a.withheld)


class AskPharmacologicalQuestion:
    def __init__(self, active: ActiveMedicationsPort, retriever: KnowledgeRetrieverPort, llm: LlmPort,
                 publisher: EventPublisher, clock: ClockPort, composer: AdviceComposer | None = None) -> None:
        self._active, self._retriever, self._llm = active, retriever, llm
        self._pub, self._clock = publisher, clock
        self._composer = composer or AdviceComposer()

    def execute(self, patient_id: str, question: str) -> AdviceDTO:
        vocab = self._retriever.vocabulary()
        active = sorted({vocab.get(i.name, i.name) for i in self._active.active_ingredients(patient_id)})
        mentioned = [m for m in extract_ingredients(question, vocab) if m not in active]
        return self._run(patient_id, question, active, mentioned)

    def check_active_medications(self, patient_id: str) -> AdviceDTO:
        """Revisión de interacciones entre los medicamentos actuales (para cachear en el móvil)."""
        vocab = self._retriever.vocabulary()
        active = sorted({vocab.get(i.name, i.name) for i in self._active.active_ingredients(patient_id)})
        return self._run(patient_id, "interacciones entre mis medicamentos actuales", active, [])

    def _run(self, patient_id: str, question: str, active: list[str], mentioned: list[str]) -> AdviceDTO:
        ingredients = sorted(set(active) | set(mentioned))
        fragments: list[KnowledgeFragment] = self._retriever.retrieve(question, ingredients) if ingredients else []
        draft = self._llm.draft(question, fragments, active, mentioned)
        advice = self._composer.compose(draft, fragments)
        now = self._clock.now()
        if advice.withheld:
            self._pub.publish([AdviceWithheld(occurred_at=now, patient_id=patient_id, reason=advice.withheld_reason or "")])
        self._pub.publish([InteractionWarningRaised(occurred_at=now, patient_id=patient_id,
                                                    ingredients=w.ingredients, severity=w.severity.name)
                           for w in advice.warnings if w.severity >= Severity.CAUTION])
        return AdviceDTO.from_domain(advice)


class IngestKnowledge:
    def __init__(self, index: KnowledgeIndexPort) -> None:
        self._index = index

    def execute(self, fragments: list[KnowledgeFragment]) -> int:
        return self._index.upsert(fragments)
