from __future__ import annotations

import re
from dataclasses import dataclass

from dosia.clinical_advice.application.ports import (
    ActiveMedicationsPort, KnowledgeIndexPort, KnowledgeRetrieverPort, LlmPort)
from dosia.clinical_advice.domain.model import (
    DISCLAIMER, AdviceComposer, AdviceWithheld, ClinicalAdvice, InteractionWarningRaised,
    KnowledgeFragment, Severity, normalize)
from dosia.shared_kernel.clock import ClockPort
from dosia.shared_kernel.events import EventPublisher

_MEDICAL_CONTEXT = re.compile(
    r"\b(?:medicamentos?|pastillas?|farmacos?|farmacolog\w*|dosis|interacciones?|"
    r"contraindicaciones?|efectos?|tom\w*|tratamiento|para\s+que\s+sirve)\b")
_COOKING_CONTEXT = re.compile(r"\b(?:cocina|cocinar|hornear|postre)\b")


def extract_ingredients(text: str, vocabulary: dict[str, str]) -> list[str]:
    cleaned = re.sub(r"[¿?¡!.,:;()\[\]{}\"'/\\-]+", " ", normalize(text))
    tokens = set(cleaned.split())
    found = {canon for alias, canon in vocabulary.items() if normalize(alias) in tokens}
    return sorted(found)


def extract_mentioned_terms(text: str, vocabulary: dict[str, str], active: list[str]) -> list[str]:
    """Combina principios activos detectados en el vocabulario y nombres de fármacos en la pregunta."""
    active_norm = {normalize(a) for a in active}
    matched = [m for m in extract_ingredients(text, vocabulary) if normalize(m) not in active_norm]
    if matched:
        return matched

    cleaned = re.sub(r"[¿?¡!.,:;()\[\]{}\"'/\\-]+", " ", normalize(text))
    stop = {
        "que", "es", "la", "el", "los", "las", "un", "una", "unos", "unas",
        "de", "del", "para", "por", "con", "sin", "en", "y", "o", "u", "a",
        "me", "mi", "mis", "tu", "tus", "su", "sus", "sirve", "funciona",
        "toma", "tomar", "pastilla", "pastillas", "medicamento", "medicamentos",
        "remedio", "puedo", "puede", "tiene", "tienen", "como", "cual", "cuales",
    }
    candidates = [tok for tok in cleaned.split() if len(tok) >= 4 and tok not in stop]
    return list(dict.fromkeys(candidates))


def is_pharmacological_question(question: str, vocabulary: dict[str, str], active: list[str]) -> bool:
    normalized = normalize(question)
    if _COOKING_CONTEXT.search(normalized):
        return False
    if _MEDICAL_CONTEXT.search(normalized):
        return True
    terms = [*active, *vocabulary.keys(), *vocabulary.values()]
    return any(
        re.search(rf"(?<!\w){re.escape(normalize(term))}(?!\w)", normalized)
        for term in terms
        if term.strip()
    )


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
        return cls(
            a.answer_text,
            [
                WarningDTO(
                    list(w.ingredients),
                    w.severity.name,
                    w.plain_language_text,
                    [f"{c.source} ({c.fragment_id})" for c in w.citations],
                )
                for w in a.warnings
            ],
            a.disclaimer,
            a.withheld,
        )


class AskPharmacologicalQuestion:
    def __init__(
        self,
        active: ActiveMedicationsPort,
        retriever: KnowledgeRetrieverPort,
        llm: LlmPort,
        publisher: EventPublisher,
        clock: ClockPort,
        composer: AdviceComposer | None = None,
    ) -> None:
        self._active, self._retriever, self._llm = active, retriever, llm
        self._pub, self._clock = publisher, clock
        self._composer = composer or AdviceComposer()

    def execute(self, patient_id: str, question: str) -> AdviceDTO:
        vocab = self._retriever.vocabulary()
        active = sorted({vocab.get(i.name, i.name) for i in self._active.active_ingredients(patient_id)})
        if not is_pharmacological_question(question, vocab, active):
            now = self._clock.now()
            self._pub.publish([AdviceWithheld(
                occurred_at=now, patient_id=patient_id, reason="OUT_OF_SCOPE")])
            return AdviceDTO(
                "Desconozco ese tema. Solo puedo orientar sobre información farmacológica "
                "de medicamentos y advertencias respaldadas por las fuentes disponibles.",
                [],
                DISCLAIMER,
                True,
            )
        mentioned = extract_mentioned_terms(question, vocab, active)
        return self._run(patient_id, question, active, mentioned)

    def check_active_medications(self, patient_id: str) -> AdviceDTO:
        """Revisión de interacciones entre los medicamentos actuales (para cachear en el móvil)."""
        vocab = self._retriever.vocabulary()
        active = sorted({vocab.get(i.name, i.name) for i in self._active.active_ingredients(patient_id)})
        return self._run(patient_id, "interacciones entre mis medicamentos actuales", active, [])

    def _run(self, patient_id: str, question: str, active: list[str], mentioned: list[str]) -> AdviceDTO:
        ingredients = sorted(set(active) | set(mentioned))
        fragments: list[KnowledgeFragment] = self._retriever.retrieve(question, ingredients)
        draft = self._llm.draft(question, fragments, active, mentioned)
        advice = self._composer.compose(draft, fragments)
        now = self._clock.now()
        if advice.withheld:
            self._pub.publish(
                [AdviceWithheld(occurred_at=now, patient_id=patient_id, reason=advice.withheld_reason or "")]
            )
        self._pub.publish(
            [
                InteractionWarningRaised(
                    occurred_at=now,
                    patient_id=patient_id,
                    ingredients=w.ingredients,
                    severity=w.severity.name,
                )
                for w in advice.warnings
                if w.severity >= Severity.CAUTION
            ]
        )
        return AdviceDTO.from_domain(advice)


class IngestKnowledge:
    def __init__(self, index: KnowledgeIndexPort) -> None:
        self._index = index

    def execute(self, fragments: list[KnowledgeFragment]) -> int:
        return self._index.upsert(fragments)