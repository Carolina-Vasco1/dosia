from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    db_path: str = field(default_factory=lambda: os.getenv("DOSIA_DB_PATH", "dosia.db"))
    mqtt_host: str | None = field(default_factory=lambda: os.getenv("DOSIA_MQTT_HOST"))
    mqtt_port: int = field(default_factory=lambda: int(os.getenv("DOSIA_MQTT_PORT", "1883")))
    database_url: str | None = field(default_factory=lambda: os.getenv("DOSIA_DATABASE_URL"))
    llm_provider: str = field(default_factory=lambda: os.getenv("DOSIA_LLM_PROVIDER", "demo"))
    knowledge_provider: str = field(default_factory=lambda: os.getenv("DOSIA_KNOWLEDGE_PROVIDER", "demo"))
    data_dir: Path = field(default_factory=lambda: Path(os.getenv(
        "DOSIA_DATA_DIR", str(Path(__file__).resolve().parents[3] / "data"))))
    background_jobs: bool = field(default_factory=lambda: os.getenv("DOSIA_BACKGROUND_JOBS", "1") == "1")
