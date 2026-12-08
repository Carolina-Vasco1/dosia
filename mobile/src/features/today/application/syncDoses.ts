import type { DoseOccurrence, OutboxItem } from "../domain/doseOccurrence";
import type { DoseStore, KeyValueStore, OutboxStore } from "../ports";

export type PushOutcome = "CONFIRMED" | "DUPLICATE" | "MERGED" | "REJECTED" | "ERROR";
export interface PushResult { confirmationId: string; outcome: PushOutcome; retry: boolean }

/** Output port hacia el backend (implementado en infrastructure/http). */
export interface SyncRemote {
  pushConfirmations(items: OutboxItem[]): Promise<PushResult[]>;
  pullChanges(cursor: number): Promise<{ cursor: number; occurrences: DoseOccurrence[] }>;
}

const CURSOR_KEY = "sync.cursor";

/** Sincronización bidireccional: 1) drena la outbox  2) trae cambios del servidor. */
export class SyncDoses {
  private inFlight: Promise<{ pushed: number; pulled: number }> | null = null;
  constructor(
    private store: DoseStore,
    private outbox: OutboxStore,
    private kv: KeyValueStore,
    private remote: SyncRemote,
    private cursorKey = CURSOR_KEY,
  ) {}

  async execute(): Promise<{ pushed: number; pulled: number }> {
    if (this.inFlight) return this.inFlight;
    const operation = this.executeOnce();
    this.inFlight = operation;
    try {
      return await operation;
    } finally {
      if (this.inFlight === operation) this.inFlight = null;
    }
  }

  private async executeOnce(): Promise<{ pushed: number; pulled: number }> {
    let pushed = 0;
    const pending = await this.outbox.pending(50);
    if (pending.length) {
      for (const r of await this.remote.pushConfirmations(pending)) {
        if (r.outcome === "CONFIRMED" || r.outcome === "DUPLICATE" || r.outcome === "MERGED") {
          await this.outbox.markSynced(r.confirmationId); pushed++;
        } else if (!r.retry) await this.outbox.markRejected(r.confirmationId); // error permanente
        else await this.outbox.bumpAttempts(r.confirmationId);
      }
    }
    let pulled = 0;
    let cursor = Number((await this.kv.get(this.cursorKey)) ?? 0);
    for (;;) {
      const page = await this.remote.pullChanges(cursor);
      if (!page.occurrences.length) break;
      await this.store.upsertFromServer(page.occurrences);
      pulled += page.occurrences.length;
      cursor = page.cursor;
      await this.kv.set(this.cursorKey, String(cursor));
      if (page.occurrences.length < 500) break;
    }
    return { pushed, pulled };
  }
}
