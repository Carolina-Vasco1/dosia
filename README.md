# DOSIA — Dispensador de medicación resiliente (DDD + Arquitectura Hexagonal)

```
dosia/
├── backend/            FastAPI (Python 3.12+) · 4 Bounded Contexts
│   └── src/dosia/
│       ├── shared_kernel/      tipos mínimos: Instant/UTC, IanaTimeZone, Clock, eventos
│       ├── identity_access/    Patient, CareCircle
│       ├── prescription/       TreatmentPlan, DoseOccurrence (core)
│       ├── dispenser_iot/      Dispenser, ingestión MQTT, deriva RTC, batería (core)
│       ├── clinical_advice/    RAG + guardarraíles de dominio
│       │   (cada contexto: domain/ · application/{ports,use_cases} · adapters/{primary,secondary})
│       └── bootstrap/          composition root, FastAPI, event bus, settings
├── device_twin/        gemelo digital: RTC simulado + outbox offline + MQTT
├── mobile/             Expo/React Native offline-first (Hoy · Pastillero · Preguntar)
├── infra/ + docker-compose.yml   Mosquitto + backend
└── backend/migrations/001_init.sql   esquema Postgres/Supabase + pgvector
```

## Backend
```bash
cd backend
pip install -e ".[dev]"
pytest                # 31 pruebas
lint-imports          # verifica las reglas hexagonales (9 contratos)
uvicorn dosia.bootstrap.main:app --reload
python scripts/seed_demo.py http://localhost:8000
```
Docs interactivas: http://localhost:8000/docs

## MQTT + gemelo digital
```bash
docker compose up -d mosquitto
DOSIA_MQTT_HOST=localhost uvicorn dosia.bootstrap.main:app
cd device_twin && pip install -r requirements.txt && python twin.py --dispenser disp-1
# twin> offline ; take ; online   -> la toma llega 1 sola vez
```

## Móvil
```bash
cd mobile && cp .env.example .env && npm install
npx expo start        # usa tu IP LAN en EXPO_PUBLIC_API_URL
npm test              # reglas de dominio TS
```
EXPO_PUBLIC_PATIENT_ID debe coincidir con el paciente creado (por defecto `rosa`).

## Estado honesto de lo entregado
| Parte | Estado |
|---|---|
| Backend (dominio, casos de uso, REST, SQLite, MQTT handler, RAG demo) | Probado: 31 tests + lint de arquitectura + smoke con uvicorn |
| Gemelo digital | Probado contra el suscriptor (sin broker real) |
| Móvil: dominio/aplicación TS | Typecheck estricto + 3 tests |
| Móvil: UI, SQLite, NetInfo, voz | **Escrito pero NO ejecutado en dispositivo** (requiere `npm install` y pruebas manuales; versiones de Expo/paquetes a verificar) |
| Gemini / pgvector | **Escrito, no probado** (necesita GOOGLE_API_KEY y Supabase) |
| Corpus clínico | **Datos DEMO no validados**; reemplazar por fuentes clínicas confiables |

## Pendiente antes de producción
- Autenticación/autorización (hoy la API es abierta; añadir JWT de Supabase y chequeo de `CareCircle.can`).
- Repos Postgres para todos los contextos (hoy: SQLite en Prescription; en memoria en Identity/Dispenser).
- Outbox transaccional en servidor + worker (hoy el bus de eventos es en proceso).
- TLS y ACL en Mosquitto; trigger para `change_seq` en Postgres (ver migración).
- Notificaciones push reales (hoy `LoggingCaregiverNotifier`).
