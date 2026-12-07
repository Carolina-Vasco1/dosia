import type { DoseOccurrence, OutboxItem } from "./domain/doseOccurrence";

/** Output ports del móvil. Los adaptadores viven en infrastructure/. */
export interface DoseStore {
  get(id: string): Promise<DoseOccurrence | null>;
  listBetween(fromIso: string, toIso: string): Promise<DoseOccurrence[]>;
  /** ATÓMICO: guarda la toma confirmada Y encola el evento en la outbox en una sola transacción. */
  recordConfirmation(occ: DoseOccurrence, item: OutboxItem): Promise<void>;
  /** Aplica cambios del servidor. Regla: no pisar una toma TAKEN local con un estado no-TAKEN. */
  upsertFromServer(occs: DoseOccurrence[]): Promise<void>;
  countPendingBetween(fromIso: string, toIso: string): Promise<number>;
}

export interface OutboxStore {
  pending(limit: number): Promise<OutboxItem[]>;
  markSynced(confirmationId: string): Promise<void>;
  markRejected(confirmationId: string): Promise<void>;
  bumpAttempts(confirmationId: string): Promise<void>;
  pendingCount(): Promise<number>;
}

export interface KeyValueStore {
  get(key: string): Promise<string | null>;
  set(key: string, value: string): Promise<void>;
}
