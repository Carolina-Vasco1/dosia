"""Punto de entrada HTTP (FastAPI). Ejecutar:  uvicorn dosia.bootstrap.api:app --reload"""
from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import FileResponse
from dotenv import load_dotenv

from dosia.bootstrap.container import Container
from dosia.bootstrap.settings import Settings
from dosia.clinical_advice.adapters.primary.rest_router import router as advice_router
from dosia.dispenser_iot.adapters.primary.rest_router import router as dispenser_router
from dosia.identity_access.adapters.primary.rest_router import router as identity_router
from dosia.prescription.adapters.primary.rest_router import router as prescription_router

log = logging.getLogger("dosia.api")


def _build_mqtt_client(settings: Settings):
    if not settings.mqtt_host:
        return None
    import paho.mqtt.client as mqtt

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="dosia-backend", clean_session=False)
    client.connect(settings.mqtt_host, settings.mqtt_port, keepalive=30)
    client.loop_start()
    return client


async def _periodic(container: Container) -> None:
    while True:
        try:
            container.mark_missed.execute()
            container.roll_horizon.execute()
        except Exception:  # noqa: BLE001
            log.exception("Fallo en el job periódico")
        await asyncio.sleep(60)


async def _periodic_device_sync(container: Container) -> None:
    while True:
        try:
            now = container.clock.now()
            await container.websocket_hub.sync_all(
                container.dispensers, container.prescription_reader, now)
            await container.websocket_hub.send_all_pings(container.dispensers, now)
        except Exception:  # noqa: BLE001
            log.exception("Fallo sincronizando gemelos WebSocket")
        await asyncio.sleep(10)


def create_app(container: Container | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        c: Container = app.state.container
        c.start_mqtt()
        tasks = (
            [asyncio.create_task(_periodic(c)), asyncio.create_task(_periodic_device_sync(c))]
            if c.settings.background_jobs
            else []
        )
        yield
        for task in tasks:
            task.cancel()

    app = FastAPI(title="DOSIA API", version="0.1.0", lifespan=lifespan)
    if container is None:
        load_dotenv(Path(__file__).resolve().parents[3] / ".env", override=False)
        settings = Settings()
        app.state.container = Container(settings, mqtt_client=_build_mqtt_client(settings))
    else:
        app.state.container = container
    for r in (identity_router, prescription_router, dispenser_router, advice_router):
        app.include_router(r)

    @app.get("/", include_in_schema=False)
    def home():
        """Front web minimalista (primary adapter estático)."""
        return FileResponse(Path(__file__).parent / "static" / "index.html")

    @app.get("/health")
    def health():
        return {"status": "ok"}

    return app


