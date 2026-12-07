import * as SQLite from "expo-sqlite";
import type { DoseOccurrence, OutboxItem } from "../../features/today/domain/doseOccurrence";
import type { DoseStore, KeyValueStore, OutboxStore } from "../../features/today/ports";

export async function openLocalDatabase(): Promise<SQLite.SQLiteDatabase> {
  const db = await SQLite.openDatabaseAsync("dosia.db");
  await db.execAsync(`
    PRAGMA journal_mode = WAL;
    CREATE TABLE IF NOT EXISTS dose_occurrence (
      id TEXT PRIMARY KEY,
      patient_id TEXT NOT NULL,
      medication_name TEXT NOT NULL,
      dose_label TEXT NOT NULL,
      scheduled_at TEXT NOT NULL,
      opens_at TEXT NOT NULL,
      closes_at TEXT NOT NULL,
      status TEXT NOT NULL,
      taken_at TEXT,
      timeliness TEXT,
      version INTEGER NOT NULL DEFAULT 0
    );
    CREATE INDEX IF NOT EXISTS ix_occ_time ON dose_occurrence (scheduled_at);
    CREATE TABLE IF NOT EXISTS outbox (
      confirmation_id TEXT PRIMARY KEY,
      occurrence_id TEXT NOT NULL,
      taken_at TEXT NOT NULL,
      source TEXT NOT NULL,
      state TEXT NOT NULL DEFAULT 'PENDING',
      attempts INTEGER NOT NULL DEFAULT 0,
      created_seq INTEGER
    );
    CREATE TABLE IF NOT EXISTS kv (
      key TEXT PRIMARY KEY,
      value TEXT NOT NULL
    );
  `);
  return db;
}

type OccRow = {
  id: string;
  patient_id: string;
  medication_name: string;
  dose_label: string;
  scheduled_at: string;
  opens_at: string;
  closes_at: string;
  status: DoseOccurrence["status"];
  taken_at: string | null;
  timeliness: string | null;
  version: number;
};

const toOcc = (r: OccRow): DoseOccurrence => ({
  id: r.id,
  patientId: r.patient_id,
  medicationName: r.medication_name,
  doseLabel: r.dose_label,
  scheduledAt: r.scheduled_at,
  opensAt: r.opens_at,
  closesAt: r.closes_at,
  status: r.status,
  takenAt: r.taken_at,
  timeliness: r.timeliness,
  version: r.version,
});

/** Adaptador SQLite que implementa DoseStore y OutboxStore de almacenamiento local. */
export class SqliteLocalStore implements DoseStore, OutboxStore {
  constructor(private db: SQLite.SQLiteDatabase) {}

  // --- DoseStore -----------------------------------------------------------
  async get(id: string) {
    const r = await this.db.getFirstAsync<OccRow>(
      "SELECT * FROM dose_occurrence WHERE id = ?",
      [id],
    );
    return r ? toOcc(r) : null;
  }

  async listBetween(from: string, to: string) {
    const rows = await this.db.getAllAsync<OccRow>(
      "SELECT * FROM dose_occurrence WHERE scheduled_at >= ? AND scheduled_at < ? ORDER BY scheduled_at",
      [from, to],
    );
    return rows.map(toOcc);
  }

  async recordConfirmation(occ: DoseOccurrence, item: OutboxItem) {
    await this.db.withTransactionAsync(async () => {
      await this.db.runAsync(
        "UPDATE dose_occurrence SET status = ?, taken_at = ?, timeliness = ? WHERE id = ?",
        [occ.status, occ.takenAt, occ.timeliness, occ.id],
      );
      await this.db.runAsync(
        "INSERT OR IGNORE INTO outbox (confirmation_id, occurrence_id, taken_at, source, state, attempts, created_seq) " +
          "VALUES (?, ?, ?, ?, 'PENDING', 0, (SELECT COALESCE(MAX(created_seq), 0) + 1 FROM outbox))",
        [item.confirmationId, item.occurrenceId, item.takenAt, item.source],
      );
    });
  }

  async upsertFromServer(occs: DoseOccurrence[]) {
    await this.db.withTransactionAsync(async () => {
      for (const o of occs) {
        const local = await this.db.getFirstAsync<{ status: string }>(
          "SELECT status FROM dose_occurrence WHERE id = ?",
          [o.id],
        );
        // Respeta una confirmación local pendiente de enviar, salvo que el servidor cancele la toma.
        if (local?.status === "TAKEN" && o.status !== "TAKEN" && o.status !== "CANCELLED") {
          continue;
        }
        await this.db.runAsync(
          `INSERT INTO dose_occurrence (
             id, patient_id, medication_name, dose_label, scheduled_at, opens_at, closes_at,
             status, taken_at, timeliness, version
           ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
           ON CONFLICT(id) DO UPDATE SET
             medication_name = excluded.medication_name,
             dose_label = excluded.dose_label,
             scheduled_at = excluded.scheduled_at,
             opens_at = excluded.opens_at,
             closes_at = excluded.closes_at,
             status = excluded.status,
             taken_at = excluded.taken_at,
             timeliness = excluded.timeliness,
             version = excluded.version`,
          [
            o.id,
            o.patientId,
            o.medicationName,
            o.doseLabel,
            o.scheduledAt,
            o.opensAt,
            o.closesAt,
            o.status,
            o.takenAt,
            o.timeliness,
            o.version,
          ],
        );
      }
    });
  }

  async countPendingBetween(from: string, to: string) {
    const r = await this.db.getFirstAsync<{ n: number }>(
      "SELECT COUNT(*) AS n FROM dose_occurrence WHERE status = 'SCHEDULED' AND scheduled_at >= ? AND scheduled_at < ?",
      [from, to],
    );
    return r?.n ?? 0;
  }

  // --- OutboxStore ---------------------------------------------------------
  async pending(limit: number): Promise<OutboxItem[]> {
    const rows = await this.db.getAllAsync<{
      confirmation_id: string;
      occurrence_id: string;
      taken_at: string;
      source: OutboxItem["source"];
      attempts: number;
    }>(
      "SELECT * FROM outbox WHERE state = 'PENDING' ORDER BY created_seq LIMIT ?",
      [limit],
    );
    return rows.map((r) => ({
      confirmationId: r.confirmation_id,
      occurrenceId: r.occurrence_id,
      takenAt: r.taken_at,
      source: r.source,
      state: "PENDING" as const,
      attempts: r.attempts,
    }));
  }

  async markSynced(id: string) {
    await this.db.runAsync("UPDATE outbox SET state = 'SYNCED' WHERE confirmation_id = ?", [id]);
  }

  async markRejected(id: string) {
    await this.db.runAsync("UPDATE outbox SET state = 'REJECTED' WHERE confirmation_id = ?", [id]);
  }

  async bumpAttempts(id: string) {
    await this.db.runAsync("UPDATE outbox SET attempts = attempts + 1 WHERE confirmation_id = ?", [id]);
  }

  async pendingCount() {
    const r = await this.db.getFirstAsync<{ n: number }>(
      "SELECT COUNT(*) AS n FROM outbox WHERE state = 'PENDING'",
    );
    return r?.n ?? 0;
  }

  // --- KeyValueStore -------------------------------------------------------
  async getKv(key: string) {
    const r = await this.db.getFirstAsync<{ value: string }>(
      "SELECT value FROM kv WHERE key = ?",
      [key],
    );
    return r?.value ?? null;
  }

  async setKv(key: string, value: string) {
    await this.db.runAsync(
      "INSERT INTO kv (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
      [key, value],
    );
  }
}

/** Adaptador fino: `get/set` del puerto KeyValueStore sobre SqliteLocalStore (evita colisión con DoseStore.get). */
export class SqliteKeyValue implements KeyValueStore {
  constructor(private store: SqliteLocalStore) {}
  get(key: string) {
    return this.store.getKv(key);
  }
  set(key: string, value: string) {
    return this.store.setKv(key, value);
  }
}