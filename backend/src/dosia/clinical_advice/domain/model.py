from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime
from enum import IntEnum

from dosia.shared_kernel.events import DomainEvent

DISCLAIMER = (
    "Esta información es solo orientativa y no reemplaza la indicación de un profesional "
    "de salud. Consulta a tu médico antes de modificar o combinar medicamentos."
)

SAFE_NO_PRESCRIBING_MSG = (
    "Solo puedo ofrecer información general y orientativa. Consulta con tu médico o "
    "farmacéutico antes de iniciar, suspender o cambiar cualquier medicamento o dosis."
)


def normalize(text: str) -> str:
    """Minúsculas sin acentos: 'Losartán' -> 'losartan'."""
    nfd = unicodedata.normalize("NFD", text.strip().lower())
    return "".join(c for c in nfd if unicodedata.category(c) != "Mn")


class Severity(IntEnum):
    INFO = 1
    CAUTION = 2
    HIGH = 3


@dataclass(frozen=True)
class ActiveIngredient:
    name: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "name", normalize(self.name))


@dataclass(frozen=True)
class Citation:
    source: str
    version: str
    fragment_id: str


@dataclass(frozen=True)
class KnowledgeFragment:
    id: str
    source: str
    version: str
    content: str
    ingredients: frozenset[str]
    severity_hint: Severity = Severity.CAUTION
    plain_text_hint: str = ""

    def citation(self) -> Citation:
        return Citation(self.source, self.version, self.id)


@dataclass(frozen=True)
class DraftWarning:
    """Candidato propuesto por el LLM (aún NO es una advertencia válida)."""

    ingredients: tuple[str, ...]
    severity: Severity
    text: str
    fragment_ids: tuple[str, ...]


@dataclass(frozen=True)
class DraftAdvice:
    answer_text: str
    warnings: tuple[DraftWarning, ...]
    confidence: float


@dataclass(frozen=True)
class InteractionWarning:
    ingredients: tuple[str, ...]
    severity: Severity
    plain_language_text: str
    citations: tuple[Citation, ...]


@dataclass(frozen=True)
class ClinicalAdvice:
    """Aggregate Root inmutable. Solo se construye vía AdviceComposer (guardarraíles)."""

    answer_text: str
    warnings: tuple[InteractionWarning, ...]
    disclaimer: str
    withheld_reason: str | None = None

    @property
    def withheld(self) -> bool:
        return self.withheld_reason is not None


@dataclass(frozen=True, kw_only=True)
class InteractionWarningRaised(DomainEvent):
    patient_id: str
    ingredients: tuple[str, ...]
    severity: str


@dataclass(frozen=True, kw_only=True)
class AdviceWithheld(DomainEvent):
    patient_id: str
    reason: str


# --- policies -----------------------------------------------------------
_PRESCRIBING = re.compile(
    r"\b(?:aument\w*|reduc\w*|disminuy\w*|suspend\w*|cambi\w*|modific\w*|ajust\w*)\s+"
    r"(?:la|tu|su|de|el)?\s*(?:dosis|medicacion|tratamiento|pastillas?)\b"
    r"|\bdeja(?:r|s)?\s+de\s+(?:tomar|usar)\b"
    r"|\btom(?:a|ar|es)\s+\d+"
    r"|\b\d+\s*(?:mg|ml|gotas?|pastillas?)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class NoPrescribingPolicy:
    """Bloquea texto que indique iniciar/suspender/cambiar dosis."""

    def violates(self, text: str) -> bool:
        return bool(_PRESCRIBING.search(normalize(text)))


@dataclass(frozen=True)
class ConfidencePolicy:
    threshold: float = 0.5

    def sufficient(self, confidence: float) -> bool:
        return confidence >= self.threshold


class AdviceComposer:
    """Domain Service: el LLM propone, el DOMINIO decide qué se muestra."""

    def __init__(
        self,
        prescribing: NoPrescribingPolicy | None = None,
        confidence: ConfidencePolicy | None = None,
    ) -> None:
        self._prescribing = prescribing or NoPrescribingPolicy()
        self._confidence = confidence or ConfidencePolicy()

    def compose(self, draft: DraftAdvice, retrieved: list[KnowledgeFragment]) -> ClinicalAdvice:
        if not retrieved:
            return self._withheld("NO_EVIDENCE")
        if not self._confidence.sufficient(draft.confidence):
            return self._withheld("LOW_CONFIDENCE")

        by_id = {f.id: f for f in retrieved}

        warnings: list[InteractionWarning] = []
        for w in draft.warnings:
            w_text = w.text.strip()
            if not w_text:
                continue
            if self._prescribing.violates(w_text):
                a, b = (list(w.ingredients) + ["", ""])[:2]
                w_text = (
                    f"No combines {a} y {b} sin consultar a tu médico o farmacéutico."
                    if a or b
                    else SAFE_NO_PRESCRIBING_MSG
                )

            # GroundingPolicy: si el borrador indica fragment_ids, conserva solo los que existen
            # en los fragmentos recuperados; si no indica fragment_ids, no inventa citas.
            if w.fragment_ids:
                citations = tuple(by_id[i].citation() for i in w.fragment_ids if i in by_id)
                if not citations:
                    continue
            else:
                citations = ()

            warnings.append(
                InteractionWarning(
                    ingredients=tuple(w.ingredients),
                    severity=w.severity,
                    plain_language_text=w_text,
                    citations=citations,
                )
            )

        warnings.sort(key=lambda x: x.severity, reverse=True)

        raw_answer = (draft.answer_text or "").strip()
        if raw_answer and self._prescribing.violates(raw_answer):
            answer = SAFE_NO_PRESCRIBING_MSG
        elif raw_answer:
            answer = raw_answer
        elif warnings:
            answer = warnings[0].plain_language_text
        else:
            return self._withheld("NO_ANSWER")

        return ClinicalAdvice(
            answer_text=answer,
            warnings=tuple(warnings),
            disclaimer=DISCLAIMER,
        )

    @staticmethod
    def _withheld(reason: str) -> ClinicalAdvice:
        return ClinicalAdvice(
            "No encontré información suficiente. Pregunta a tu médico o farmacéutico.",
            (),
            DISCLAIMER,
            withheld_reason=reason,
        )