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
└── backend/migrations/               esquema Postgres/Supabase + pgvector
```

## Backend
```bash
cd backend
pip install -e ".[dev]"
pytest                # 41 pruebas
lint-imports          # verifica las reglas hexagonales (9 contratos)
uvicorn dosia.bootstrap.main:app --reload
python scripts/seed_demo.py http://localhost:8000
```
Docs interactivas: http://localhost:8000/docs

El backend carga `backend/.env` al iniciar. Para usar Supabase y Gemini configura
`DOSIA_DATABASE_URL`, `DOSIA_KNOWLEDGE_PROVIDER=pgvector`,
`DOSIA_LLM_PROVIDER=gemini` y `GOOGLE_API_KEY` allí; las credenciales no deben
ponerse en la app móvil. Ejecuta las migraciones en orden antes de conectar:
`001_init.sql` crea el esquema y `002_prescription_schedule_rows.sql` mueve los
horarios del JSON antiguo a `prescription_schedule`, con una fila por horario.
No se debe desplegar el backend nuevo hasta aplicar la segunda migración.
Con `DOSIA_DATABASE_URL` se persisten planes y tomas en Postgres; pacientes,
cuidadores y registro de dispensadores siguen en memoria y se pierden al reiniciar.
El corpus incluido en `backend/data/knowledge_seed.jsonl` es de demostración y
no está validado clínicamente.

## MQTT + gemelo digital
```bash
docker compose up -d mosquitto
DOSIA_MQTT_HOST=localhost uvicorn dosia.bootstrap.main:app
cd device_twin && pip install -r requirements.txt && python twin.py --dispenser disp-1
# twin> offline ; take ; online   -> la toma llega 1 sola vez
```
El adaptador del backend se configura con `DOSIA_MQTT_HOST` y
`DOSIA_MQTT_PORT`. Antes de enviar horarios, registra el dispositivo con
`POST /patients/{patient_id}/dispenser` usando el mismo ID que `--dispenser`.
El teléfono programa sus propias alertas locales con sonido desde los horarios
del plan; no depende de que el dispensador tenga conexión.

`device_twin/twin.py` y `digital_twin_3d` son simuladores: reciben horarios,
simulan dispensar/retirar y reportan telemetría por MQTT/WebSocket. No accionan
un motor ni leen sensores físicos. Para completar esos pasos hace falta el
hardware y firmware del dispensador, con el contrato MQTT definido en el código.

## Gemelo digital 3D (WebSocket)
```bash
cd digital_twin_3d
npm install
npm run dev
```
Abre la URL que muestra Vite. El gemelo se conecta a
`ws://localhost:8000/ws/dispenser/disp-1`; copia `.env.example` a `.env` si
necesitas cambiar el endpoint o el ID. Registra el dispositivo primero con
`python backend/scripts/seed_demo.py http://localhost:8000` o con
`POST /patients/{patient_id}/dispenser`.

El backend envía `PING` y snapshots `DISPENSE_DOSE` con `action: SCHEDULE`.
El gemelo informa `DOSE_DISPENSED`, `DOSE_TAKEN`, `JAM_DETECTED` y
`TELEMETRY_HEARTBEAT`. Dispensar una pastilla no la marca como tomada: solo el
evento de sensor `DOSE_TAKEN` confirma la toma. El modo Demo Offline conserva
horarios y eventos pendientes en el navegador; al reconectar, el backend
confirma secuencias recibidas para evitar duplicados.
Para una demostración inmediata, usa “Simular dispensado ahora” y luego
“Simular retiro de pastilla”; ambos eventos se envían al backend por WebSocket
y la app refleja la confirmación. Las dosis reales también se dispensan al llegar
su horario; el control manual es solo una herramienta de prueba.

## Móvil
```bash
cd mobile && cp .env.example .env && npm install
npx expo start        # usa tu IP LAN en EXPO_PUBLIC_API_URL
npm test              # reglas de dominio TS
```
EXPO_PUBLIC_PATIENT_ID debe coincidir con el paciente creado (por defecto `rosa`).
En “Mi pastillero” se puede elegir la fecha de inicio; desde ese día, cada
horario se repite diariamente. Si el inicio es futuro, se programa una alerta
para el primer día y la repetición diaria se activa cuando la app sincroniza
en esa fecha.
La app solicita permiso de notificaciones para programar recordatorios diarios;
si se deniega, hay que habilitar sonido/notificaciones en los ajustes del teléfono.
La pantalla Hoy muestra las tomas de hoy y todas las programadas después de hoy
dentro de las próximas 72 horas. Al abrir Hoy o guardar/eliminar una pastilla,
la app espera una sincronización con el backend antes de refrescar la vista.

## Estado honesto de lo entregado
| Parte | Estado |
|---|---|
| Backend (REST, persistencia local, eventos IoT, RAG demo) | 39 pruebas automatizadas pasan; el adaptador Postgres/Supabase requiere prueba con una instancia de staging |
| Gemelo digital | Flujo MQTT/WebSocket probado con simuladores; no probado con broker/hardware físico |
| Móvil: dominio y aplicación TS | Typecheck y 7 pruebas automatizadas pasan |
| Móvil: UI y notificaciones Android | Debe probarse en un teléfono con una development build; Expo Go reportó un error nativo al crear el canal |
| Gemini / pgvector | Requiere credenciales y validación de integración en staging |
| Corpus clínico | **Datos DEMO no validados**; reemplazar por fuentes clínicas confiables |

## Pendiente antes de producción
- Autenticación/autorización (hoy la API es abierta; añadir JWT de Supabase y chequeo de `CareCircle.can`).
- Persistencia Postgres para Identity y Dispenser (hoy permanecen en memoria).
- Outbox transaccional en servidor + worker (hoy el bus de eventos es en proceso).
- TLS, ACL y credenciales por dispositivo en Mosquitto; probar migraciones y sincronización contra Supabase de staging.
- Notificaciones push reales para cuidadores (hoy `LoggingCaregiverNotifier` solo registra alertas en el backend).
- Integrar y validar el motor, sensor, batería y firmware del dispensador físico; los gemelos actuales solo simulan estos componentes.
- Build Android de desarrollo/producción y pruebas de recordatorios en dispositivo físico.
