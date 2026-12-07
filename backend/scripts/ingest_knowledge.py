"""Carga el corpus JSONL en el índice vectorial (pgvector).
   DOSIA_KNOWLEDGE_PROVIDER=pgvector DOSIA_DATABASE_URL=... python scripts/ingest_knowledge.py"""
from pathlib import Path

from dosia.bootstrap.container import Container
from dosia.bootstrap.settings import Settings
from dosia.clinical_advice.adapters.secondary.in_memory_knowledge import load_fragments

if __name__ == "__main__":
    c = Container(Settings())
    n = c.ingest_knowledge.execute(load_fragments(Path(__file__).resolve().parents[1] / "data" / "knowledge_seed.jsonl"))
    print(f"{n} fragmentos indexados")
