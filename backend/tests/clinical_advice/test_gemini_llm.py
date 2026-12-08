from __future__ import annotations

import sys
from types import ModuleType, SimpleNamespace

from dosia.clinical_advice.adapters.secondary.gemini_llm import (
    DEFAULT_GEMINI_MODEL, GeminiDraftAdapter)
from dosia.clinical_advice.domain.model import KnowledgeFragment


class FakeChatGoogleGenerativeAI:
    instance: FakeChatGoogleGenerativeAI

    def __init__(self, **kwargs) -> None:
        self.kwargs = kwargs
        type(self).instance = self

    def with_structured_output(self, schema):
        self.schema = schema
        return self

    def invoke(self, prompt):
        self.prompt = prompt
        return SimpleNamespace(answer_text="Respuesta clara.", warnings=[], confidence=0.9)


def install_fake_langchain(monkeypatch) -> None:
    fake_module = ModuleType("langchain_google_genai")
    fake_module.ChatGoogleGenerativeAI = FakeChatGoogleGenerativeAI
    monkeypatch.setitem(sys.modules, "langchain_google_genai", fake_module)


def test_default_gemini_prompt_includes_question_and_retrieved_evidence(monkeypatch):
    install_fake_langchain(monkeypatch)
    adapter = GeminiDraftAdapter()
    fragment = KnowledgeFragment(
        "f-losartan", "clinical-source", "2026-01",
        "El texto recuperado sobre losartán.", frozenset({"losartan"}),
    )

    draft = adapter.draft(
        "¿Para qué sirve el losartán?", [fragment], ["losartan"], ["losartan"])

    assert FakeChatGoogleGenerativeAI.instance.kwargs == {"model": DEFAULT_GEMINI_MODEL}
    assert "¿Para qué sirve el losartán?" in FakeChatGoogleGenerativeAI.instance.prompt
    assert "El texto recuperado sobre losartán." in FakeChatGoogleGenerativeAI.instance.prompt
    assert draft.answer_text == "Respuesta clara."
    assert draft.confidence == 0.9


def test_custom_gemini_model_keeps_deterministic_temperature(monkeypatch):
    install_fake_langchain(monkeypatch)

    GeminiDraftAdapter(model="custom-model")

    assert FakeChatGoogleGenerativeAI.instance.kwargs == {
        "model": "custom-model",
        "temperature": 0,
    }
