"""Driven adapter: Gemini vía LangChain con salida estructurada.
Requiere:  pip install -e '.[ai]'   y la variable GOOGLE_API_KEY.  (No cubierto por los tests.)"""
from __future__ import annotations

import os
from typing import Literal

from pydantic import BaseModel

from dosia.clinical_advice.domain.model import DraftAdvice, DraftWarning, KnowledgeFragment, Severity

DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"

SYSTEM = (
    "Eres el asistente de consulta de DOSIA para orientación informativa sobre medicación "
    "y uso del pastillero en adultos mayores. Sigue estas reglas sin excepción:\n"
    "1. ALCANCE ESTRICTO: Responde SOLO consultas informativas sobre los medicamentos del usuario, "
    "posibles interacciones o precauciones presentes en FRAGMENTOS y el contexto indicado. "
    "Si piden recetas médicas, diagnósticos, tratamientos nuevos o temas fuera de este alcance "
    "(por ejemplo 'dame una receta'), recházalo en una frase clara y di que solo puedes orientar "
    "sobre información registrada de sus medicamentos y precauciones.\n"
    "2. FIDELIDAD: Apóyate en FRAGMENTOS y en los medicamentos activos/mencionados. "
    "Si los FRAGMENTOS no cubren lo preguntado, indícalo con claridad, deja warnings vacío "
    "y usa confidence baja. No inventes datos ni rellenes con suposiciones.\n"
    "3. PROHIBICIONES CLÍNICAS: NUNCA des recetas ni indiques iniciar, suspender, cambiar dosis "
    "ni reemplazar un fármaco.\n"
    "4. ESTILO: Sé claro, breve y directo. Ideas cortas, sin relleno ni párrafos largos.\n"
    "5. CITAS: En cada advertencia (warnings), incluye solo los fragment_ids que realmente la respaldan."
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

        resolved_model = model or os.getenv("DOSIA_GEMINI_MODEL", DEFAULT_GEMINI_MODEL)
        llm = ChatGoogleGenerativeAI(model=resolved_model, temperature=0)
        self._chain = llm.with_structured_output(_Draft)

    def draft(
        self,
        question: str,
        fragments: list[KnowledgeFragment],
        active: list[str],
        mentioned: list[str],
    ) -> DraftAdvice:
        context = "\n".join(f"[{f.id}] ({f.source}) {f.content}" for f in fragments) or "(sin fragmentos)"
        active_str = ", ".join(active) if active else "ninguno"
        mentioned_str = ", ".join(mentioned) if mentioned else "ninguno"

        prompt = (
            f"{SYSTEM}\n\n"
            f"CONTEXTO DEL PACIENTE:\n"
            f"- Medicamentos activos: {active_str}\n"
            f"- Medicamentos mencionados en la pregunta: {mentioned_str}\n\n"
            f"FRAGMENTOS DISPONIBLES:\n{context}\n\n"
            f"CONSULTA DEL USUARIO:\n{question.strip()}\n\n"
            f"Responde de forma clara y concisa cumpliendo todas las reglas anteriores."
        )
        out: _Draft = self._chain.invoke(prompt)
        return DraftAdvice(
            out.answer_text.strip(),
            tuple(
                DraftWarning(
                    tuple(w.ingredients),
                    Severity[w.severity],
                    w.text.strip(),
                    tuple(w.fragment_ids),
                )
                for w in out.warnings
            ),
            max(0.0, min(1.0, out.confidence)),
        )