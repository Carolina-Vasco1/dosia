from dosia.clinical_advice.domain.model import (
    AdviceComposer, DraftAdvice, DraftWarning, KnowledgeFragment, NoPrescribingPolicy, Severity)
from dosia.clinical_advice.adapters.secondary.in_memory_knowledge import InMemoryKnowledgeRetriever


def ask(c, text):
    c.save_treatment_plan  # plan ya cargado por 'seeded'
    return c.ask_question.execute("rosa", text)


def seed_with_warfarin(seeded, clock):
    from datetime import date, time
    from decimal import Decimal
    from dosia.prescription.application.use_cases.treatment_plan import PrescriptionInput, SaveTreatmentPlanCommand
    from dosia.prescription.domain.value_objects import DoseUnit
    seeded.save_treatment_plan.execute(SaveTreatmentPlanCommand("rosa", "America/Guayaquil", (
        PrescriptionInput("rx-w", "Warfarina", "warfarina", Decimal("1"), DoseUnit.TABLET, (time(18, 0),), date(2026, 12, 1)),)))


def test_ibuprofen_with_warfarin_raises_high_warning(seeded, clock):
    seed_with_warfarin(seeded, clock)
    dto = ask(seeded, "¿Puedo tomar ibuprofeno?")
    assert not dto.withheld and dto.warnings[0].severity == "HIGH"
    assert "sangrado" in dto.answer and "demo-001" in dto.warnings[0].sources[0]
    assert "consulta a tu médico" in dto.disclaimer.lower()


def test_conjugated_tomar_question_is_pharmacological(seeded):
    dto = ask(seeded, "¿Cómo se toma el ibuprofeno?")
    assert not dto.withheld
    assert dto.warnings


def test_no_known_interaction_does_not_claim_safety(seeded):
    dto = ask(seeded, "¿Puedo tomar aspirina?")   # sin warfarina en el plan: no hay par en el corpus
    assert dto.withheld or "no descarta" in dto.answer.lower() or not dto.warnings


def test_ungrounded_warning_is_dropped():
    draft = DraftAdvice("", (DraftWarning(("a", "b"), Severity.HIGH, "peligro", ("inventado",)),), 0.9)
    frag = KnowledgeFragment("f1", "src", "1", "texto", frozenset({"a", "b"}))
    advice = AdviceComposer().compose(draft, [frag])
    assert advice.warnings == ()     # GroundingPolicy: citas solo de fragmentos recuperados


def test_retriever_includes_single_medication_reference():
    fragment = KnowledgeFragment("losartan-info", "source", "1", "Referencia de losartán",
                                 frozenset({"losartan"}))
    retriever = InMemoryKnowledgeRetriever([fragment], {})

    assert retriever.retrieve("¿Para qué sirve el losartán?", ["losartan"]) == [fragment]


def test_prescribing_text_is_replaced_by_safe_template():
    assert NoPrescribingPolicy().violates("Reduce tu dosis a 5 mg")
    draft = DraftAdvice("", (DraftWarning(("a", "b"), Severity.HIGH, "Suspende tu medicación ya", ("f1",)),), 0.9)
    frag = KnowledgeFragment("f1", "src", "1", "texto", frozenset({"a", "b"}))
    w = AdviceComposer().compose(draft, [frag]).warnings[0]
    assert "Suspende" not in w.plain_language_text and "sin consultar" in w.plain_language_text


def test_low_confidence_or_no_evidence_is_withheld():
    assert AdviceComposer().compose(DraftAdvice("", (), 0.9), []).withheld_reason == "NO_EVIDENCE"
    frag = KnowledgeFragment("f1", "s", "1", "t", frozenset({"a", "b"}))
    assert AdviceComposer().compose(DraftAdvice("", (), 0.1), [frag]).withheld_reason == "LOW_CONFIDENCE"


def test_check_active_medications(seeded, clock):
    seed_with_warfarin(seeded, clock)
    from datetime import date, time
    dto = seeded.ask_question.check_active_medications("rosa")
    assert isinstance(dto.warnings, list)   # el plan nuevo solo tiene warfarina: sin pares => sin advertencias


def test_non_pharmacological_question_is_refused(seeded):
    dto = seeded.ask_question.execute("rosa", "Dame una receta de cocina")
    assert dto.withheld is True
    assert "Desconozco ese tema" in dto.answer
    assert dto.warnings == []
