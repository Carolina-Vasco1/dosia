from datetime import timedelta

from fastapi.testclient import TestClient

from dosia.bootstrap.api import create_app
from dosia.shared_kernel.types import iso


def client_for(container):
    return TestClient(create_app(container))


def test_full_http_flow_offline_sync(container, clock):
    api = client_for(container)
    assert api.post("/patients", json={"id": "rosa", "name": "Rosa"}).status_code == 201
    assert api.post("/patients/rosa/dispenser", json={"dispenser_id": "d1"}).status_code == 201
    r = api.put("/patients/rosa/treatment-plan", json={"time_zone": "America/Guayaquil", "prescriptions": [
        {"id": "rx1", "medication_name": "Losartán", "active_ingredient": "losartan", "quantity": 1,
         "local_times": ["14:00"], "start": "2026-12-01"}]})
    assert r.status_code == 200 and r.json()["created"] >= 3

    cur = api.get("/patients/rosa/doses/current").json()
    assert cur["medication_name"] == "Losartán"

    item = {"occurrence_id": cur["id"], "confirmation_id": "c-1",
            "taken_at": iso(clock.now() - timedelta(minutes=3)), "source": "APP"}
    first = api.post("/sync/doses", json={"items": [item, item]}).json()["results"]   # reenvío en el mismo lote
    assert [x["outcome"] for x in first] == ["CONFIRMED", "DUPLICATE"]
    bad = api.post("/sync/doses", json={"items": [{**item, "occurrence_id": "nope", "confirmation_id": "z"}]}).json()
    assert bad["results"][0]["retry"] is False and bad["results"][0]["error"] == "NOT_FOUND"

    pull = api.get("/sync/changes", params={"patient_id": "rosa", "cursor": 0}).json()
    assert any(o["status"] == "TAKEN" for o in pull["occurrences"])
    pill = api.get("/patients/rosa/pillbox").json()
    assert pill["connectivity"] == "ONLINE" and "pending_today" in pill


def test_ask_endpoint(container):
    api = client_for(container)
    api.put("/patients/rosa/treatment-plan", json={"prescriptions": [
        {"id": "w", "medication_name": "Warfarina", "quantity": 1, "local_times": ["08:00"], "start": "2026-12-01"}]})
    body = api.post("/advice/ask", json={"patient_id": "rosa", "question": "¿Puedo tomar ibuprofeno?"}).json()
    assert body["warnings"][0]["severity"] == "HIGH"


def test_prescription_crud_endpoints(container):
    api = client_for(container)
    created = api.post("/patients/rosa/prescriptions", json={
        "medication_name": "Losartán",
        "quantity": 1,
        "local_times": ["14:00"],
        "start": "2026-12-02",
    })
    assert created.status_code == 201
    prescription_id = created.json()["id"]

    updated = api.put(f"/patients/rosa/prescriptions/{prescription_id}", json={
        "medication_name": "Losartán",
        "quantity": 2,
        "local_times": ["14:00", "20:00"],
        "start": "2026-12-02",
    })
    assert updated.status_code == 200
    listed = api.get("/patients/rosa/prescriptions").json()["prescriptions"]
    assert listed == [{
        "id": prescription_id,
        "medication_name": "Losartán",
        "quantity": "2",
        "unit": "pastilla",
        "times": ["14:00", "20:00"],
        "start": "2026-12-02",
        "end": None,
    }]

    edited = api.put(f"/patients/rosa/prescriptions/{prescription_id}", json={
        "medication_name": "Losartán ajustado",
        "quantity": 3,
        "local_times": ["14:00"],
    })
    assert edited.status_code == 200
    current = api.get("/patients/rosa/doses/current").json()
    assert current["medication_name"] == "Losartán ajustado"
    assert current["dose_label"] == "3 pastillas"

    assert api.delete(f"/patients/rosa/prescriptions/{prescription_id}").status_code == 200
    assert api.get("/patients/rosa/prescriptions").json()["prescriptions"] == []


def test_prescription_start_date_delays_future_doses(container):
    api = client_for(container)
    created = api.post("/patients/rosa/prescriptions", json={
        "medication_name": "Losartán",
        "quantity": 1,
        "local_times": ["14:00"],
        "start": "2026-12-04",
    })

    assert created.status_code == 201
    assert api.get("/patients/rosa/prescriptions").json()["prescriptions"][0]["start"] == "2026-12-04"
    assert api.get("/patients/rosa/doses/current").json() is None


def test_prescription_crud_rejects_unknown_ids(container):
    api = client_for(container)
    body = {"medication_name": "Losartán", "quantity": 1, "local_times": ["14:00"]}

    assert api.put("/patients/rosa/prescriptions/missing", json=body).status_code == 404
    assert api.delete("/patients/rosa/prescriptions/missing").status_code == 404


def test_websocket_twin_receives_ping_and_dose_schedule(container):
    api = client_for(container)
    assert api.post("/patients/rosa/dispenser", json={"dispenser_id": "disp-1"}).status_code == 201
    created = api.post("/patients/rosa/prescriptions", json={
        "medication_name": "Losartán",
        "quantity": 1,
        "local_times": ["14:00"],
    })
    assert created.status_code == 201

    with api.websocket_connect("/ws/dispenser/disp-1") as socket:
        assert socket.receive_json()["type"] == "PING"
        schedule = socket.receive_json()
        assert schedule["type"] == "DISPENSE_DOSE"
        assert schedule["action"] == "SCHEDULE"
        assert any(item["medication_name"] == "Losartán" for item in schedule["items"])
