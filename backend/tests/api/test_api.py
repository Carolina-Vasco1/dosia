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
