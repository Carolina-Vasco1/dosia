"""Composition root: el ÚNICO lugar donde se conocen todos los adaptadores."""
from __future__ import annotations

import logging

from dosia.bootstrap.event_bus import InMemoryEventBus
from dosia.bootstrap.notifications import LoggingCaregiverNotifier
from dosia.bootstrap.settings import Settings
from dosia.clinical_advice.adapters.secondary.in_memory_knowledge import (
    DeterministicDraftAdapter, InMemoryKnowledgeRetriever)
from dosia.clinical_advice.adapters.secondary.prescription_acl import PrescriptionActiveMedicationsAdapter
from dosia.clinical_advice.application.use_cases.advice import AskPharmacologicalQuestion, IngestKnowledge
from dosia.dispenser_iot.adapters.primary.mqtt_subscriber import MqttEventSubscriber
from dosia.dispenser_iot.adapters.primary.websocket_gateway import DispenserWebSocketHub
from dosia.dispenser_iot.adapters.secondary.in_memory_dispenser_repository import InMemoryDispenserRepository
from dosia.dispenser_iot.adapters.secondary.mqtt_device_gateway import MqttDeviceGateway, NullDeviceGateway
from dosia.dispenser_iot.adapters.secondary.prescription_acl import (
    PrescriptionDoseConfirmationAdapter, PrescriptionReadAdapter)
from dosia.dispenser_iot.application.use_cases.dispenser import (
    GetDispenserStatus, IngestDeviceEvent, PublishScheduleToDevice, RegisterDispenser)
from dosia.dispenser_iot.domain.model import (
    BatteryLow, DispenserBackOnline, DispenserJamDetected, DispenserWentOffline)
from dosia.identity_access.adapters.secondary.in_memory_repositories import (
    InMemoryCareCircleRepository, InMemoryPatientRepository)
from dosia.identity_access.application.use_cases.identity import (
    ChangePatientTimeZone, LinkCaregiver, RegisterPatient, RevokeCaregiver)
from dosia.identity_access.domain.model import PatientTimeZoneChanged
from dosia.prescription.adapters.secondary.postgres_repositories import (
    PostgresDatabase, PostgresDoseOccurrenceRepository, PostgresTreatmentPlanRepository)
from dosia.prescription.adapters.secondary.sqlite_repositories import (
    SqliteDatabase, SqliteDoseOccurrenceRepository, SqliteTreatmentPlanRepository)
from dosia.prescription.application.use_cases.confirm_dose import ConfirmDose
from dosia.prescription.application.use_cases.prescriptions import ListPrescriptions, RemovePrescription, UpsertPrescription
from dosia.prescription.application.use_cases.queries import GetCurrentDose, GetNextDose, PullChanges
from dosia.prescription.application.use_cases.treatment_plan import (
    MarkMissedDoses, ReanchorSchedules, RollOccurrenceHorizon, SaveTreatmentPlan)
from dosia.prescription.domain.events import DoseConfirmed, DoseMissed, TreatmentPlanChanged
from dosia.shared_kernel.clock import ClockPort, SystemClock
from dosia.shared_kernel.types import iso

log = logging.getLogger("dosia.bootstrap")


class Container:
    def __init__(self, settings: Settings | None = None, clock: ClockPort | None = None,
                 mqtt_client=None, knowledge=None, llm=None) -> None:
        s = self.settings = settings or Settings()
        self.clock = clock or SystemClock()
        self.bus = InMemoryEventBus()

        # --- secondary adapters (Supabase/Postgres si hay DOSIA_DATABASE_URL, sino SQLite)
        if s.database_url:
            pg_db = PostgresDatabase(s.database_url)
            self.occurrences = PostgresDoseOccurrenceRepository(pg_db)
            self.plans = PostgresTreatmentPlanRepository(pg_db)
            log.info("Persistencia de prescripciones y tomas conectada a PostgreSQL/Supabase")
        else:
            db = SqliteDatabase(s.db_path)
            self.occurrences = SqliteDoseOccurrenceRepository(db)
            self.plans = SqliteTreatmentPlanRepository(db)
            log.info("Persistencia de prescripciones y tomas usando SQLite local (%s)", s.db_path)

        self.patients = InMemoryPatientRepository()
        self.circles = InMemoryCareCircleRepository()
        self.dispensers = InMemoryDispenserRepository()
        self.notifier = LoggingCaregiverNotifier(self.circles)
        self.mqtt_client = mqtt_client
        self.gateway = MqttDeviceGateway(mqtt_client) if mqtt_client else NullDeviceGateway()
        self.knowledge = knowledge or self._build_knowledge()
        self.llm = llm or self._build_llm()

        # --- use cases: IdentityAccess
        self.register_patient = RegisterPatient(self.patients)
        self.link_caregiver = LinkCaregiver(self.circles, self.bus, self.clock)
        self.revoke_caregiver = RevokeCaregiver(self.circles, self.bus, self.clock)
        self.change_time_zone = ChangePatientTimeZone(self.patients, self.bus, self.clock)

        # --- use cases: Prescription
        self.confirm_dose = ConfirmDose(self.occurrences, self.bus, self.clock)
        self.get_current_dose = GetCurrentDose(self.occurrences, self.clock)
        self.get_next_dose = GetNextDose(self.occurrences, self.clock)
        self.pull_changes = PullChanges(self.occurrences)
        self.save_treatment_plan = SaveTreatmentPlan(self.plans, self.occurrences, self.bus, self.clock)
        self.upsert_prescription = UpsertPrescription(self.plans, self.occurrences, self.bus, self.clock)
        self.remove_prescription = RemovePrescription(self.plans, self.occurrences, self.bus, self.clock)
        self.list_prescriptions = ListPrescriptions(self.plans)
        self.reanchor_schedules = ReanchorSchedules(self.plans, self.occurrences, self.bus, self.clock)
        self.roll_horizon = RollOccurrenceHorizon(self.plans, self.occurrences, self.clock)
        self.mark_missed = MarkMissedDoses(self.occurrences, self.bus, self.clock)

        # --- use cases: DispenserIoT (con ACL hacia Prescription)
        rx = PrescriptionReadAdapter(self.occurrences, self.plans, self.clock)
        self.prescription_reader = rx
        self.websocket_hub = DispenserWebSocketHub()
        self.register_dispenser = RegisterDispenser(self.dispensers)
        self.ingest_device_event = IngestDeviceEvent(
            self.dispensers, PrescriptionDoseConfirmationAdapter(self.confirm_dose),
            self.gateway, self.bus, self.clock)
        self.publish_schedule = PublishScheduleToDevice(self.dispensers, rx, self.gateway)
        self.get_dispenser_status = GetDispenserStatus(self.dispensers, rx)

        # --- use cases: ClinicalAdvice (con ACL hacia Prescription)
        self.ask_question = AskPharmacologicalQuestion(
            PrescriptionActiveMedicationsAdapter(self.plans), self.knowledge, self.llm, self.bus, self.clock)
        self.ingest_knowledge = IngestKnowledge(self.knowledge)

        self.mqtt_subscriber = MqttEventSubscriber(self.ingest_device_event, mqtt_client) if mqtt_client else None
        self._wire_events()

    # ------------------------------------------------------------------
    def _build_knowledge(self):
        s = self.settings
        if s.knowledge_provider == "pgvector":
            from dosia.clinical_advice.adapters.secondary.pgvector_retriever import PgVectorKnowledge
            assert s.database_url, "DOSIA_DATABASE_URL requerido para pgvector"
            return PgVectorKnowledge(s.database_url)
        return InMemoryKnowledgeRetriever.from_files(s.data_dir / "knowledge_seed.jsonl", s.data_dir / "drug_aliases.json")

    def _build_llm(self):
        if self.settings.llm_provider == "gemini":
            from dosia.clinical_advice.adapters.secondary.gemini_llm import GeminiDraftAdapter
            return GeminiDraftAdapter()
        return DeterministicDraftAdapter()

    def _on_plan_changed(self, e: TreatmentPlanChanged) -> None:
        plan = self.plans.get(e.patient_id)
        active_ids = {p.id for p in plan.prescriptions if p.active} if plan else set()
        # Si el repositorio soporta cancelar ocurrencias de prescripciones eliminadas/inactivas:
        if hasattr(self.occurrences, "cancel_by_prescription") and plan:
            now_iso = iso(self.clock.now())
            # Revisa todas las ocurrencias recientes para cancelar las que ya no estén activas
            start_dt = self.clock.now().replace(hour=0, minute=0, second=0, microsecond=0)
            end_dt = start_dt.replace(hour=23, minute=59, second=59)
            for occ in self.occurrences.list_between(e.patient_id, start_dt, end_dt):
                if occ.prescription_id not in active_ids and occ.status.value != "CANCELLED":
                    self.occurrences.cancel_by_prescription(e.patient_id, occ.prescription_id, now_iso)
        self.publish_schedule.execute(e.patient_id)

    def _wire_events(self) -> None:
        bus = self.bus
        bus.subscribe(PatientTimeZoneChanged, lambda e: self.reanchor_schedules.execute(e.patient_id, e.time_zone))
        bus.subscribe(TreatmentPlanChanged, self._on_plan_changed)

        def on_confirmed(e: DoseConfirmed) -> None:
            if e.source != "CAREGIVER":
                self.notifier.notify_caregivers(e.patient_id, f"Tu paciente tomó {e.medication_name} ({e.timeliness}).")
        bus.subscribe(DoseConfirmed, on_confirmed)
        bus.subscribe(DoseMissed, lambda e: self.notifier.notify_caregivers(
            e.patient_id, f"No se registró la toma de {e.medication_name}."))
        bus.subscribe(BatteryLow, lambda e: self.notifier.notify_caregivers(
            e.patient_id, f"Batería baja del pastillero ({e.percent} %)."))
        bus.subscribe(DispenserJamDetected, lambda e: self.notifier.notify_caregivers(
            e.patient_id, "Se detectó un atasco en el pastillero."))
        bus.subscribe(DispenserWentOffline, lambda e: self.notifier.notify_caregivers(
            e.patient_id, "El pastillero perdió la conexión."))
        bus.subscribe(DispenserBackOnline, lambda e: self.notifier.notify_caregivers(
            e.patient_id, "El pastillero volvió a conectarse."))

    def start_mqtt(self) -> None:
        if self.mqtt_client and self.mqtt_subscriber:
            self.mqtt_subscriber.start()