"""ACL ClinicalAdvice -> Prescription: traduce el plan vigente a ActiveIngredient (modelo propio)."""
from __future__ import annotations

from dosia.clinical_advice.domain.model import ActiveIngredient
from dosia.prescription.application.ports import TreatmentPlanRepository


class PrescriptionActiveMedicationsAdapter:
    def __init__(self, plans: TreatmentPlanRepository) -> None:
        self._plans = plans

    def active_ingredients(self, patient_id: str) -> list[ActiveIngredient]:
        plan = self._plans.get(patient_id)
        if plan is None:
            return []
        return [ActiveIngredient(p.regimen.active_ingredient) for p in plan.active_prescriptions]
