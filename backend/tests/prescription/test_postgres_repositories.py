from contextlib import contextmanager
from datetime import date, time
from decimal import Decimal
from threading import RLock

import psycopg
import pytest

from dosia.prescription.adapters.secondary.postgres_repositories import (
    PostgresDatabase,
    PostgresTreatmentPlanRepository,
)
from dosia.prescription.domain.treatment_plan import Prescription, TreatmentPlan
from dosia.prescription.domain.value_objects import (
    DoseRegimen,
    DoseUnit,
    MedicationId,
    PrescriptionId,
    Schedule,
)
from dosia.shared_kernel.types import IanaTimeZone


class MemoryCursor:
    def __init__(self, connection):
        self.connection = connection
        self.result = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def execute(self, query, params):
        statement = " ".join(query.split()).lower()
        if statement.startswith("insert into treatment_plan"):
            patient_id, time_zone = params
            self.connection.plans[patient_id] = {"time_zone": time_zone}
        elif statement.startswith("delete from prescription_schedule"):
            patient_id, = params
            self.connection.rows = [row for row in self.connection.rows if row["patient_id"] != patient_id]
        elif statement.startswith("select time_zone"):
            self.result = self.connection.plans.get(params[0])
        elif statement.startswith("select prescription_id"):
            self.result = [
                row for row in self.connection.rows
                if row["patient_id"] == params[0]
            ]
        else:
            raise AssertionError(f"Unexpected SQL statement: {statement}")

    def executemany(self, _query, rows):
        columns = (
            "patient_id", "prescription_id", "medication_name", "active_ingredient",
            "quantity", "unit", "start_date", "end_date", "local_time", "active",
        )
        self.connection.rows.extend(dict(zip(columns, row)) for row in rows)

    def fetchone(self):
        return self.result

    def fetchall(self):
        return self.result


class MemoryConnection:
    def __init__(self):
        self.plans = {}
        self.rows = []

    def cursor(self):
        return MemoryCursor(self)

    def commit(self):
        pass

    def rollback(self):
        pass


class MemoryDatabase:
    def __init__(self):
        self.conn = MemoryConnection()
        self.lock = RLock()

    @contextmanager
    def cursor(self):
        with self.lock:
            with self.conn.cursor() as cursor:
                yield cursor

    def commit(self):
        self.conn.commit()

    def rollback(self):
        self.conn.rollback()


class DisconnectCursor:
    def __init__(self, connection):
        self.connection = connection

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def execute(self, query, _params=None):
        if query == "disconnect":
            raise psycopg.OperationalError("server closed the connection")


class DisconnectConnection:
    def __init__(self):
        self.closed = False

    def cursor(self):
        return DisconnectCursor(self)

    def commit(self):
        pass

    def rollback(self):
        pass

    def close(self):
        self.closed = True


def test_postgres_plan_repository_stores_one_row_per_time_and_rebuilds_plan():
    database = MemoryDatabase()
    repository = PostgresTreatmentPlanRepository(database)
    zone = IanaTimeZone("America/Guayaquil")
    plan = TreatmentPlan(
        patient_id="rosa",
        zone=zone,
        prescriptions=[
            Prescription(
                id=PrescriptionId("rx-1"),
                regimen=DoseRegimen(
                    MedicationId("rx-1"),
                    "Losartán",
                    "losartan",
                    Decimal("1"),
                    DoseUnit.TABLET,
                ),
                schedule=Schedule((time(14, 0), time(20, 0)), zone, date(2026, 12, 7)),
            )
        ],
    )

    repository.save(plan)

    assert len(database.conn.rows) == 2
    restored = repository.get("rosa")
    assert restored is not None
    assert len(restored.prescriptions) == 1
    assert restored.prescriptions[0].schedule.local_times == (time(14, 0), time(20, 0))


def test_postgres_database_reconnects_after_server_closes_connection(monkeypatch):
    connections = []

    def connect(*_args, **_kwargs):
        connection = DisconnectConnection()
        connections.append(connection)
        return connection

    monkeypatch.setattr("dosia.prescription.adapters.secondary.postgres_repositories.psycopg.connect", connect)
    database = PostgresDatabase("test-dsn")
    stale_connection = database.conn

    with pytest.raises(psycopg.OperationalError, match="server closed"):
        with database.cursor() as cursor:
            cursor.execute("disconnect")

    with database.cursor():
        pass

    assert stale_connection.closed
    assert database.conn is not stale_connection
    assert len(connections) == 2
