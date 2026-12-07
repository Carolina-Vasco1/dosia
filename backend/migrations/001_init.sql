-- Esquema equivalente para Supabase / Postgres (producción)
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS dose_occurrence (
    id              text PRIMARY KEY,
    patient_id      text NOT NULL,
    prescription_id text NOT NULL,
    medication_name text NOT NULL,
    dose_label      text NOT NULL,
    scheduled_at    timestamptz NOT NULL,
    opens_at        timestamptz NOT NULL,
    closes_at       timestamptz NOT NULL,
    status          text NOT NULL CHECK (status IN ('SCHEDULED','TAKEN','MISSED','CANCELLED')),
    taken_at        timestamptz,
    timeliness      text,
    confirmations   jsonb NOT NULL DEFAULT '[]',
    updated_at      timestamptz NOT NULL,
    version         integer NOT NULL DEFAULT 0,
    change_seq      bigint GENERATED ALWAYS AS IDENTITY,   -- cursor monótono de sincronización
    UNIQUE (prescription_id, scheduled_at)
);
CREATE INDEX IF NOT EXISTS ix_occ_patient_time ON dose_occurrence (patient_id, scheduled_at);

CREATE TABLE IF NOT EXISTS treatment_plan (patient_id text PRIMARY KEY, body jsonb NOT NULL);

CREATE TABLE IF NOT EXISTS drug_alias (alias text PRIMARY KEY, canonical text NOT NULL);

CREATE TABLE IF NOT EXISTS knowledge_chunk (
    id          text PRIMARY KEY,
    source      text NOT NULL,
    version     text NOT NULL,
    content     text NOT NULL,
    ingredients text[] NOT NULL,
    severity    text NOT NULL DEFAULT 'CAUTION',
    plain_text  text,
    embedding   vector(768) NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_chunk_embedding ON knowledge_chunk USING hnsw (embedding vector_cosine_ops);
CREATE INDEX IF NOT EXISTS ix_chunk_ingredients ON knowledge_chunk USING gin (ingredients);
-- NOTA: en Postgres, change_seq debe reasignarse en cada UPDATE (nextval) para que las
-- modificaciones aparezcan en /sync/changes; un trigger BEFORE UPDATE lo resuelve.
