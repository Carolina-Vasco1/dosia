from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    db_path: str = os.getenv("DOSIA_DB_PATH", "dosia.db")
    mqtt_host: str | None = os.getenv("DOSIA_MQTT_HOST")
    mqtt_port: int = int(os.getenv("DOSIA_MQTT_PORT", "1883"))
    database_url: str | None = os.getenv("DOSIA_DATABASE_URL")       # Supabase/Postgres (pgvector)
    llm_provider: str = os.getenv("DOSIA_LLM_PROVIDER", "demo")      # demo | gemini
    knowledge_provider: str = os.getenv("DOSIA_KNOWLEDGE_PROVIDER", "demo")  # demo | pgvector
    data_dir: Path = Path(os.getenv("DOSIA_DATA_DIR", Path(__file__).resolve().parents[3] / "data"))
    background_jobs: bool = os.getenv("DOSIA_BACKGROUND_JOBS", "1") == "1"
