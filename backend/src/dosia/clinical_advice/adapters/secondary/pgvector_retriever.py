"""Driven adapter: recuperación vectorial en Postgres/Supabase (pgvector) + embeddings de Gemini.
Esquema en backend/migrations/001_init.sql. Requiere el extra '[ai]'. (No cubierto por los tests.)"""
from __future__ import annotations

import os

from dosia.clinical_advice.domain.model import KnowledgeFragment, Severity, normalize

EMBED_DIM = int(os.getenv("DOSIA_EMBEDDING_DIM", "768"))


class PgVectorKnowledge:
    def __init__(self, dsn: str, embedding_model: str | None = None) -> None:
        import psycopg
        from langchain_google_genai import GoogleGenerativeAIEmbeddings
        from pgvector.psycopg import register_vector

        self._conn = psycopg.connect(dsn, autocommit=True)
        register_vector(self._conn)
        self._emb = GoogleGenerativeAIEmbeddings(
            model=embedding_model or os.getenv("DOSIA_EMBEDDING_MODEL", "models/gemini-embedding-001"),
            output_dimensionality=EMBED_DIM)

    def vocabulary(self) -> dict[str, str]:
        rows = self._conn.execute("SELECT alias, canonical FROM drug_alias").fetchall()
        return {normalize(a): normalize(c) for a, c in rows}

    def retrieve(self, query: str, ingredients: list[str], k: int = 6) -> list[KnowledgeFragment]:
        vec = self._emb.embed_query(query)
        rows = self._conn.execute(
            """SELECT id, source, version, content, ingredients, severity, plain_text
               FROM knowledge_chunk
               WHERE cardinality(ARRAY(SELECT unnest(ingredients) INTERSECT SELECT unnest(%s::text[]))) >= 1
               ORDER BY embedding <=> %s::vector LIMIT %s""",
            ([normalize(i) for i in ingredients], vec, k)).fetchall()
        return [KnowledgeFragment(r[0], r[1], r[2], r[3], frozenset(r[4]), Severity[r[5]], r[6] or "")
                for r in rows]

    def upsert(self, fragments: list[KnowledgeFragment]) -> int:
        vectors = self._emb.embed_documents([f.content for f in fragments])
        for f, v in zip(fragments, vectors):
            self._conn.execute(
                """INSERT INTO knowledge_chunk (id, source, version, content, ingredients, severity, plain_text, embedding)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
                   ON CONFLICT (id) DO UPDATE SET source=EXCLUDED.source, version=EXCLUDED.version,
                     content=EXCLUDED.content, ingredients=EXCLUDED.ingredients, severity=EXCLUDED.severity,
                     plain_text=EXCLUDED.plain_text, embedding=EXCLUDED.embedding""",
                (f.id, f.source, f.version, f.content, sorted(f.ingredients), f.severity_hint.name,
                 f.plain_text_hint, v))
        return len(fragments)
