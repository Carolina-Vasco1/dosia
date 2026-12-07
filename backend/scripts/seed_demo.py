"""Crea a Rosa con Losartán 14:00 y Atorvastatina 20:00 contra una API en marcha.
   python scripts/seed_demo.py http://localhost:8000"""
import json
import sys
import urllib.request

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000"


def call(method, path, body=None):
    req = urllib.request.Request(BASE + path, method=method, data=json.dumps(body).encode() if body else None,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read() or "null")


print(call("POST", "/patients", {"id": "rosa", "name": "Rosa", "time_zone": "America/Guayaquil"}))
print(call("POST", "/patients/rosa/caregivers", {"caregiver_id": "hija", "name": "Hija de Rosa"}))
print(call("POST", "/patients/rosa/dispenser", {"dispenser_id": "disp-1"}))
print(call("PUT", "/patients/rosa/treatment-plan", {"time_zone": "America/Guayaquil", "prescriptions": [
    {"id": "rx-losartan", "medication_name": "Losartán", "active_ingredient": "losartan", "quantity": 1,
     "local_times": ["14:00"], "start": "2026-12-01"},
    {"id": "rx-atorva", "medication_name": "Atorvastatina", "active_ingredient": "atorvastatina", "quantity": 1,
     "local_times": ["20:00"], "start": "2026-12-01"},
    {"id": "rx-warfarina", "medication_name": "Warfarina", "active_ingredient": "warfarina", "quantity": 1,
     "local_times": ["18:00"], "start": "2026-12-01"}]}))
