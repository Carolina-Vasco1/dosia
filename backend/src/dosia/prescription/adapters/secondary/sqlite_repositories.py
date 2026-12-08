"""Driven adapter: persistencia SQLite (desarrollo / pruebas / modo standalone).

El esquema equivalente para Postgres/Supabase está en backend/migrations/001_init.sql.
`version` implementa optimistic locking y `change_seq` un cursor monótono de sincronización.
"""
from __future__ import annotations

import json
import sqlite3
import threading
from datetime import date, datetime, time
from decimal import Decimal

from dosia.prescription.application.errors import ConcurrencyError
from dosia.prescription.domain.dose_occurrence import Confirmation, DoseOccurrence, OccurrenceStatus
from dosia.prescription.domain.treatment_plan import Prescription, TreatmentPlan
from dosia.prescription.domain.value_objects import (
    DoseOccurrenceId, DoseRegimen, DoseUnit, IntakeSource, IntakeWindow, MedicationId,
    PrescriptionId, Schedule)
from dosia.shared_kernel.types import IanaTimeZone, iso, parse_instant

SCHEMA = """
CREATE TABLE IF NOT EXISTS dose_occurrence (
    id TEXT PRIMARY KEY,
    patient_id TEXT NOT NULL,
    prescription_id TEXT NOT NULL,
    medication_name TEXT NOT NULL,
    dose_label TEXT NOT NULL,
    scheduled_at TEXT NOT NULL,
    opens_at TEXT NOT NULL,
    closes_at TEXT NOT NULL,
    status TEXT NOT NULL,
    taken_at TEXT,
    timeliness TEXT,
    confirmations TEXT NOT NULL DEFAULT '[]',
    updated_at TEXT NOT NULL,
    version INTEGER NOT NULL DEFAULT 0,
    change_seq INTEGER NOT NULL,
    UNIQUE (prescription_id, scheduled_at)
);
CREATE INDEX IF NOT EXISTS ix_occ_patient_time ON dose_occurrence (patient_id, scheduled_at);
CREATE INDEX IF NOT EXISTS ix_occ_patient_seq ON dose_occurrence (patient_id, change_seq);
CREATE TABLE IF NOT EXISTS treatment_plan (
    patient_id TEXT PRIMARY KEY,
    body TEXT NOT NULL
);
"""


class SqliteDatabase:
    def __init__(self, path: str = ":memory:") -> None:
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.lock = threading.RLock()
        with self.lock:
            self.conn.executescript(SCHEMA)
            self.conn.commit()


class SqliteDoseOccurrenceRepository:
    def __init__(self, db: SqliteDatabase) -> None:
        self._db = db

    # --- helpers --------------------------------------------------------
    def _next_seq(self) -> int:
        row = self._db.conn.execute("SELECT COALESCE(MAX(change_seq), 0) + 1 FROM dose_occurrence").fetchone()
        return int(row[0])

    @staticmethod
    def _to_row(o: DoseOccurrence) -> dict:
        return {
            "id": o.id.value, "patient_id": o.patient_id, "prescription_id": o.prescription_id,
            "medication_name": o.medication_name, "dose_label": o.dose_label,
            "scheduled_at": iso(o.scheduled_at), "opens_at": iso(o.window.opens_at),
            "closes_at": iso(o.window.closes_at), "status": o.status.value,
            "taken_at": iso(o.taken_at) if o.taken_at else None, "timeliness": o.timeliness,
            "confirmations": json.dumps([
                {"id": c.confirmation_id, "source": c.source.value, "taken_at": iso(c.taken_at)}
                for c in o.confirmations]),
            "updated_at": iso(o.updated_at),
        }

    @staticmethod
    def _from_row(r: sqlite3.Row) -> DoseOccurrence:
        return DoseOccurrence(
            id=DoseOccurrenceId(r["id"]), patient_id=r["patient_id"],
            prescription_id=r["prescription_id"], medication_name=r["medication_name"],
            dose_label=r["dose_label"], scheduled_at=parse_instant(r["scheduled_at"]),
            window=IntakeWindow(parse_instant(r["opens_at"]), parse_instant(r["closes_at"])),
            status=OccurrenceStatus(r["status"]),
            taken_at=parse_instant(r["taken_at"]) if r["taken_at"] else None,
            timeliness=r["timeliness"],
            confirmations=[Confirmation(c["id"], IntakeSource(c["source"]), parse_instant(c["taken_at"]))
                           for c in json.loads(r["confirmations"])],
            updated_at=parse_instant(r["updated_at"]), version=r["version"])

    # --- port -----------------------------------------------------------
    def get(self, occurrence_id: str) -> DoseOccurrence | None:
        with self._db.lock:
            r = self._db.conn.execute("SELECT * FROM dose_occurrence WHERE id=?", (occurrence_id,)).fetchone()
        return self._from_row(r) if r else None

    def add_if_absent(self, occurrence: DoseOccurrence) -> bool:
        row = self._to_row(occurrence)
        with self._db.lock:
            row["change_seq"] = self._next_seq()
            cur = self._db.conn.execute(
                """INSERT OR IGNORE INTO dose_occurrence
                   (id, patient_id, prescription_id, medication_name, dose_label, scheduled_at,
                    opens_at, closes_at, status, taken_at, timeliness, confirmations, updated_at,
                    version, change_seq)
                   VALUES (:id, :patient_id, :prescription_id, :medication_name, :dose_label,
                           :scheduled_at, :opens_at, :closes_at, :status, :taken_at, :timeliness,
                           :confirmations, :updated_at, 0, :change_seq)""", row)
            self._db.conn.commit()
            return cur.rowcount == 1

    def save(self, occurrence: DoseOccurrence) -> None:
        row = self._to_row(occurrence)
        with self._db.lock:
            row["change_seq"] = self._next_seq()
            row["expected"] = occurrence.version
            cur = self._db.conn.execute(
                """UPDATE dose_occurrence SET medication_name=:medication_name,
                   dose_label=:dose_label, status=:status, taken_at=:taken_at,
                   timeliness=:timeliness, confirmations=:confirmations, updated_at=:updated_at,
                   change_seq=:change_seq, version=version+1
                   WHERE id=:id AND version=:expected""", row)
            self._db.conn.commit()
            if cur.rowcount == 0:
                raise ConcurrencyError(occurrence.id.value)
        occurrence.version += 1

    def _query(self, sql: str, params: tuple) -> list[DoseOccurrence]:
        with self._db.lock:
            return [self._from_row(r) for r in self._db.conn.execute(sql, params).fetchall()]

    def list_between(self, patient_id: str, start: datetime, end: datetime) -> list[DoseOccurrence]:
        return self._query(
            "SELECT * FROM dose_occurrence WHERE patient_id=? AND scheduled_at>=? AND scheduled_at<? "
            "ORDER BY scheduled_at", (patient_id, iso(start), iso(end)))

    def list_scheduled_from(self, patient_id: str, start: datetime) -> list[DoseOccurrence]:
        return self._query(
            "SELECT * FROM dose_occurrence WHERE patient_id=? AND status='SCHEDULED' AND scheduled_at>=? "
            "ORDER BY scheduled_at", (patient_id, iso(start)))

    def list_overdue(self, now: datetime) -> list[DoseOccurrence]:
        return self._query(
            "SELECT * FROM dose_occurrence WHERE status='SCHEDULED' AND closes_at<? ORDER BY scheduled_at",
            (iso(now),))

    def list_changed_since(self, patient_id: str, cursor: int, limit: int = 500):
        with self._db.lock:
            rows = self._db.conn.execute(
                "SELECT * FROM dose_occurrence WHERE patient_id=? AND change_seq>? "
                "ORDER BY change_seq LIMIT ?", (patient_id, cursor, limit)).fetchall()
        if not rows:
            return [], cursor
        return [self._from_row(r) for r in rows], int(rows[-1]["change_seq"])


class SqliteTreatmentPlanRepository:
    def __init__(self, db: SqliteDatabase) -> None:
        self._db = db

    def get(self, patient_id: str) -> TreatmentPlan | None:
        with self._db.lock:
            r = self._db.conn.execute("SELECT body FROM treatment_plan WHERE patient_id=?", (patient_id,)).fetchone()
        if not r:
            return None
        body = json.loads(r["body"])
        zone = IanaTimeZone(body["zone"])
        plan = TreatmentPlan(patient_id=patient_id, zone=zone)
        for p in body["prescriptions"]:
            plan.prescriptions.append(Prescription(
                id=PrescriptionId(p["id"]),
                regimen=DoseRegimen(MedicationId(p["id"]), p["name"], p["ingredient"],
                                    Decimal(p["quantity"]), DoseUnit(p["unit"])),
                schedule=Schedule(tuple(time.fromisoformat(t) for t in p["times"]), zone,
                                  date.fromisoformat(p["start"]),
                                  date.fromisoformat(p["end"]) if p["end"] else None),
                active=p["active"]))
        return plan

    def save(self, plan: TreatmentPlan) -> None:
        body = json.dumps({"zone": plan.zone.name, "prescriptions": [{
            "id": p.id, "name": p.regimen.medication_name, "ingredient": p.regimen.active_ingredient,
            "quantity": str(p.regimen.quantity), "unit": p.regimen.unit.value,
            "times": [t.isoformat() for t in p.schedule.local_times],
            "start": p.schedule.start.isoformat(),
            "end": p.schedule.end.isoformat() if p.schedule.end else None,
            "active": p.active} for p in plan.prescriptions]})
        with self._db.lock:
            self._db.conn.execute(
                "INSERT INTO treatment_plan (patient_id, body) VALUES (?, ?) "
                "ON CONFLICT(patient_id) DO UPDATE SET body=excluded.body", (plan.patient_id, body))
            self._db.conn.commit()

    def list_patient_ids(self) -> list[str]:
        with self._db.lock:
            return [r[0] for r in self._db.conn.execute("SELECT patient_id FROM treatment_plan")]
