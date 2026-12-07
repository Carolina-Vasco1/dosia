from __future__ import annotations

import json
import threading
from datetime import date, datetime, time, timezone
from decimal import Decimal

import psycopg
from psycopg.rows import dict_row

from dosia.prescription.application.errors import ConcurrencyError
from dosia.prescription.domain.dose_occurrence import Confirmation, DoseOccurrence, OccurrenceStatus
from dosia.prescription.domain.treatment_plan import Prescription, TreatmentPlan
from dosia.prescription.domain.value_objects import (
    DoseOccurrenceId, DoseRegimen, DoseUnit, IntakeSource, IntakeWindow, MedicationId,
    PrescriptionId, Schedule)
from dosia.shared_kernel.types import IanaTimeZone, iso, parse_instant

PG_SCHEMA = """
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
    change_seq BIGINT NOT NULL,
    UNIQUE (prescription_id, scheduled_at)
);
CREATE INDEX IF NOT EXISTS ix_occ_patient_time ON dose_occurrence (patient_id, scheduled_at);
CREATE INDEX IF NOT EXISTS ix_occ_patient_seq ON dose_occurrence (patient_id, change_seq);
CREATE TABLE IF NOT EXISTS treatment_plan (
    patient_id TEXT PRIMARY KEY,
    body TEXT NOT NULL
);
"""


def _decode_json_field(raw: object, fallback: object) -> object:
    if raw is None:
        return fallback
    if isinstance(raw, (dict, list)):
        return raw
    if isinstance(raw, (bytes, bytearray)):
        return json.loads(raw.decode("utf-8"))
    if isinstance(raw, str):
        text = raw.strip()
        return json.loads(text) if text else fallback
    raise TypeError(f"Tipo inesperado para campo JSON en Postgres: {type(raw).__name__}")


def _parse_dt(raw: object) -> datetime:
    if isinstance(raw, datetime):
        dt = raw if raw.tzinfo is not None else raw.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    if isinstance(raw, str):
        return parse_instant(raw)
    raise TypeError(f"Tipo inesperado para timestamp en Postgres: {type(raw).__name__}")


class PostgresDatabase:
    def __init__(self, dsn: str) -> None:
        self.conn = psycopg.connect(dsn, row_factory=dict_row, autocommit=False)
        self.lock = threading.RLock()
        with self.lock:
            with self.conn.cursor() as cur:
                cur.execute(PG_SCHEMA)
            self.conn.commit()


class PostgresDoseOccurrenceRepository:
    def __init__(self, db: PostgresDatabase) -> None:
        self._db = db

    def _next_seq(self, cur) -> int:
        cur.execute("SELECT COALESCE(MAX(change_seq), 0) + 1 AS next_seq FROM dose_occurrence")
        row = cur.fetchone()
        return int(row["next_seq"]) if row else 1

    @staticmethod
    def _to_row(o: DoseOccurrence) -> dict:
        return {
            "id": o.id.value,
            "patient_id": o.patient_id,
            "prescription_id": o.prescription_id,
            "medication_name": o.medication_name,
            "dose_label": o.dose_label,
            "scheduled_at": iso(o.scheduled_at),
            "opens_at": iso(o.window.opens_at),
            "closes_at": iso(o.window.closes_at),
            "status": o.status.value,
            "taken_at": iso(o.taken_at) if o.taken_at else None,
            "timeliness": o.timeliness,
            "confirmations": json.dumps([
                {"id": c.confirmation_id, "source": c.source.value, "taken_at": iso(c.taken_at)}
                for c in o.confirmations
            ]),
            "updated_at": iso(o.updated_at),
        }

    @staticmethod
    def _from_row(r: dict) -> DoseOccurrence:
        raw_confirmations = _decode_json_field(r.get("confirmations"), [])
        confirmations_list = raw_confirmations if isinstance(raw_confirmations, list) else []
        return DoseOccurrence(
            id=DoseOccurrenceId(r["id"]),
            patient_id=r["patient_id"],
            prescription_id=r["prescription_id"],
            medication_name=r["medication_name"],
            dose_label=r["dose_label"],
            scheduled_at=_parse_dt(r["scheduled_at"]),
            window=IntakeWindow(_parse_dt(r["opens_at"]), _parse_dt(r["closes_at"])),
            status=OccurrenceStatus(r["status"]),
            taken_at=_parse_dt(r["taken_at"]) if r.get("taken_at") else None,
            timeliness=r["timeliness"],
            confirmations=[
                Confirmation(c["id"], IntakeSource(c["source"]), _parse_dt(c["taken_at"]))
                for c in confirmations_list
            ],
            updated_at=_parse_dt(r["updated_at"]),
            version=int(r["version"]),
        )

    def get(self, occurrence_id: str) -> DoseOccurrence | None:
        with self._db.lock:
            with self._db.conn.cursor() as cur:
                cur.execute("SELECT * FROM dose_occurrence WHERE id = %s", (occurrence_id,))
                r = cur.fetchone()
        return self._from_row(r) if r else None

    def add_if_absent(self, occurrence: DoseOccurrence) -> bool:
        row = self._to_row(occurrence)
        with self._db.lock:
            with self._db.conn.cursor() as cur:
                row["change_seq"] = self._next_seq(cur)
                cur.execute(
                    """
                    INSERT INTO dose_occurrence
                        (id, patient_id, prescription_id, medication_name, dose_label, scheduled_at,
                         opens_at, closes_at, status, taken_at, timeliness, confirmations, updated_at,
                         version, change_seq)
                    VALUES
                        (%(id)s, %(patient_id)s, %(prescription_id)s, %(medication_name)s, %(dose_label)s,
                         %(scheduled_at)s, %(opens_at)s, %(closes_at)s, %(status)s, %(taken_at)s,
                         %(timeliness)s, %(confirmations)s, %(updated_at)s, 0, %(change_seq)s)
                    ON CONFLICT (prescription_id, scheduled_at) DO NOTHING
                    """,
                    row,
                )
                inserted = cur.rowcount == 1
            self._db.conn.commit()
            return inserted

    def save(self, occurrence: DoseOccurrence) -> None:
        row = self._to_row(occurrence)
        with self._db.lock:
            with self._db.conn.cursor() as cur:
                row["change_seq"] = self._next_seq(cur)
                row["expected"] = occurrence.version
                cur.execute(
                    """
                    UPDATE dose_occurrence
                    SET status = %(status)s,
                        taken_at = %(taken_at)s,
                        timeliness = %(timeliness)s,
                        confirmations = %(confirmations)s,
                        updated_at = %(updated_at)s,
                        change_seq = %(change_seq)s,
                        version = version + 1
                    WHERE id = %(id)s AND version = %(expected)s
                    """,
                    row,
                )
                updated = cur.rowcount
            self._db.conn.commit()
            if updated == 0:
                raise ConcurrencyError(occurrence.id.value)
        occurrence.version += 1

    def cancel_by_prescription(self, patient_id: str, prescription_id: str, updated_at_iso: str) -> int:
        """Marca como CANCELLED las ocurrencias pendientes de una prescripción eliminada y avanza change_seq."""
        with self._db.lock:
            with self._db.conn.cursor() as cur:
                next_seq = self._next_seq(cur)
                cur.execute(
                    """
                    UPDATE dose_occurrence
                    SET status = 'CANCELLED',
                        updated_at = %s,
                        change_seq = %s,
                        version = version + 1
                    WHERE patient_id = %s
                      AND prescription_id = %s
                      AND status != 'CANCELLED'
                    """,
                    (updated_at_iso, next_seq, patient_id, prescription_id),
                )
                count = cur.rowcount
            self._db.conn.commit()
            return count

    def _query(self, sql: str, params: tuple) -> list[DoseOccurrence]:
        with self._db.lock:
            with self._db.conn.cursor() as cur:
                cur.execute(sql, params)
                rows = cur.fetchall()
        return [self._from_row(r) for r in rows]

    def list_between(self, patient_id: str, start: datetime, end: datetime) -> list[DoseOccurrence]:
        return self._query(
            "SELECT * FROM dose_occurrence WHERE patient_id = %s AND scheduled_at >= %s AND scheduled_at < %s "
            "ORDER BY scheduled_at",
            (patient_id, iso(start), iso(end)),
        )

    def list_scheduled_from(self, patient_id: str, start: datetime) -> list[DoseOccurrence]:
        return self._query(
            "SELECT * FROM dose_occurrence WHERE patient_id = %s AND status = 'SCHEDULED' AND scheduled_at >= %s "
            "ORDER BY scheduled_at",
            (patient_id, iso(start)),
        )

    def list_overdue(self, now: datetime) -> list[DoseOccurrence]:
        return self._query(
            "SELECT * FROM dose_occurrence WHERE status = 'SCHEDULED' AND closes_at < %s ORDER BY scheduled_at",
            (iso(now),),
        )

    def list_changed_since(self, patient_id: str, cursor: int, limit: int = 500):
        with self._db.lock:
            with self._db.conn.cursor() as cur:
                cur.execute(
                    "SELECT * FROM dose_occurrence WHERE patient_id = %s AND change_seq > %s "
                    "ORDER BY change_seq LIMIT %s",
                    (patient_id, cursor, limit),
                )
                rows = cur.fetchall()
        if not rows:
            return [], cursor
        return [self._from_row(r) for r in rows], int(rows[-1]["change_seq"])


class PostgresTreatmentPlanRepository:
    def __init__(self, db: PostgresDatabase) -> None:
        self._db = db

    def get(self, patient_id: str) -> TreatmentPlan | None:
        with self._db.lock:
            with self._db.conn.cursor() as cur:
                cur.execute("SELECT body FROM treatment_plan WHERE patient_id = %s", (patient_id,))
                r = cur.fetchone()
        if not r or r.get("body") is None:
            return None

        decoded = _decode_json_field(r["body"], {})
        if not isinstance(decoded, dict) or "zone" not in decoded:
            return None

        zone = IanaTimeZone(decoded["zone"])
        plan = TreatmentPlan(patient_id=patient_id, zone=zone)
        for p in decoded.get("prescriptions", []):
            plan.prescriptions.append(
                Prescription(
                    id=PrescriptionId(p["id"]),
                    regimen=DoseRegimen(
                        MedicationId(p["id"]),
                        p["name"],
                        p["ingredient"],
                        Decimal(str(p["quantity"])),
                        DoseUnit(p["unit"]),
                    ),
                    schedule=Schedule(
                        tuple(time.fromisoformat(t) for t in p["times"]),
                        zone,
                        date.fromisoformat(p["start"]),
                        date.fromisoformat(p["end"]) if p.get("end") else None,
                    ),
                    active=bool(p.get("active", True)),
                )
            )
        return plan

    def save(self, plan: TreatmentPlan) -> None:
        payload = json.dumps({
            "zone": plan.zone.name,
            "prescriptions": [
                {
                    "id": p.id,
                    "name": p.regimen.medication_name,
                    "ingredient": p.regimen.active_ingredient,
                    "quantity": str(p.regimen.quantity),
                    "unit": p.regimen.unit.value,
                    "times": [t.isoformat() for t in p.schedule.local_times],
                    "start": p.schedule.start.isoformat(),
                    "end": p.schedule.end.isoformat() if p.schedule.end else None,
                    "active": p.active,
                }
                for p in plan.prescriptions
            ],
        })
        with self._db.lock:
            with self._db.conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO treatment_plan (patient_id, body)
                    VALUES (%s, %s)
                    ON CONFLICT (patient_id) DO UPDATE SET body = EXCLUDED.body
                    """,
                    (plan.patient_id, payload),
                )
            self._db.conn.commit()

    def list_patient_ids(self) -> list[str]:
        with self._db.lock:
            with self._db.conn.cursor() as cur:
                cur.execute("SELECT patient_id FROM treatment_plan")
                rows = cur.fetchall()
        return [r["patient_id"] for r in rows]