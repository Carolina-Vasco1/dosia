"""Driven adapter: Gemini vía LangChain con salida estructurada.
Requiere:  pip install -e '.[ai]'   y la variable GOOGLE_API_KEY.  (No cubierto por los tests.)"""
from __future__ import annotations

import os
from typing import Literal

from pydantic import BaseModel

from dosia.clinical_advice.domain.model import DraftAdvice, DraftWarning, KnowledgeFragment, Severity

SYSTEM = (
    "Eres un asistente informativo de farmacología para personas mayores. Responde SOLO con lo que "
    "aparece en los FRAGMENTOS. Si no hay evidencia suficiente, devuelve warnings vacío y confidence baja. "
    "Usa lenguaje claro y frases cortas. NUNCA indiques iniciar, suspender ni cambiar dosis. "
    "Cada advertencia debe citar los ids de los fragmentos que la respaldan."
)


class _Warning(BaseModel):
    ingredients: list[str]
    severity: Literal["INFO", "CAUTION", "HIGH"]
    text: str
    fragment_ids: list[str]


class _Draft(BaseModel):
    answer_text: str
    warnings: list[_Warning]
    confidence: float


class GeminiDraftAdapter:
    def __init__(self, model: str | None = None) -> None:
        from langchain_google_genai import ChatGoogleGenerativeAI  # import diferido (extra opcional)
        llm = ChatGoogleGenerativeAI(model=model or os.getenv("DOSIA_GEMINI_MODEL", "gemini-2.5-flash"),
                                     temperature=0)
        self._chain = llm.with_structured_output(_Draft)

    def draft(self, question: str, fragments: list[KnowledgeFragment],
              active: list[str], mentioned: list[str]) -> DraftAdvice:
        context = "\n".join(f"[{f.id}] ({f.source}) {f.content}" for f in fragments) or "(sin fragmentos)"
        prompt = (f"{SYSTEM}\n\nMEDICAMENTOS ACTIVOS: {', '.join(active) or 'ninguno'}\n"
                  f"MENCIONADOS EN LA PREGUNTA: {', '.join(mentioned) or 'ninguno'}\n"
                  f"FRAGMENTOS:\n{context}\n\nPREGUNTA: {question}")
        out: _Draft = self._chain.invoke(prompt)
        return DraftAdvice(out.answer_text,
                           tuple(DraftWarning(tuple(w.ingredients), Severity[w.severity], w.text, tuple(w.fragment_ids))
                                 for w in out.warnings),
                           max(0.0, min(1.0, out.confidence)))
