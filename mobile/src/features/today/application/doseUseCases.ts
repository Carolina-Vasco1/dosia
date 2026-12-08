import type { Clock } from "../../../shared/clock";
import { confirmLocally, isCurrent, type DoseOccurrence } from "../domain/doseOccurrence";
import type { DoseStore } from "../ports";
import { filterUpcomingDoses } from "./upcomingDoses";

export interface SyncTrigger { kick(): void }

/** Input port: "Ya la tomé". Funciona SIN internet. */
export class ConfirmDose {
  constructor(
    private store: DoseStore,
    private clock: Clock,
    private newId: () => string,
    private sync: SyncTrigger,
  ) {}

  async execute(occurrenceId: string): Promise<DoseOccurrence> {
    const occ = await this.store.get(occurrenceId);
    if (!occ) throw new Error("Toma no encontrada");
    const now = this.clock.now();
    const { occurrence, changed } = confirmLocally(occ, now, now);
    if (!changed) return occurrence;
    await this.store.recordConfirmation(occurrence, {
      confirmationId: this.newId(),
      occurrenceId,
      takenAt: now.toISOString(),
      source: "APP",
      state: "PENDING",
      attempts: 0,
    });
    this.sync.kick();
    return occurrence;
  }
}

export class GetCurrentDose {
  constructor(private store: DoseStore, private clock: Clock) {}
  async execute(): Promise<DoseOccurrence | null> {
    const now = this.clock.now();
    const from = new Date(now.getTime() - 3 * 3600_000).toISOString();
    const to = new Date(now.getTime() + 3600_000).toISOString();
    return (await this.store.listBetween(from, to))
      .find((o) => o.status !== "CANCELLED" && isCurrent(o, now)) ?? null;
  }
}

export class GetNextDose {
  constructor(private store: DoseStore, private clock: Clock) {}
  async execute(): Promise<DoseOccurrence | null> {
    const now = this.clock.now();
    const to = new Date(now.getTime() + 48 * 3600_000).toISOString();
    return (await this.store.listBetween(now.toISOString(), to))
      .find((o) => o.status === "SCHEDULED" && Date.parse(o.scheduledAt) > now.getTime()) ?? null;
  }
}

/** Tomas programadas en las próximas 72 horas, igual que el horizonte del backend. */
export class GetUpcomingDoses {
  constructor(private store: DoseStore, private clock: Clock) {}
  async execute(): Promise<DoseOccurrence[]> {
    const now = this.clock.now();
    const to = new Date(now.getTime() + 72 * 3600_000).toISOString();
    return filterUpcomingDoses(await this.store.listBetween(now.toISOString(), to), now);
  }
}

/** Todas las tomas de HOY (hora local del dispositivo), excluyendo canceladas/eliminadas. */
export class GetTodayDoses {
  constructor(private store: DoseStore, private clock: Clock) {}
  async execute(): Promise<DoseOccurrence[]> {
    const start = new Date(this.clock.now());
    start.setHours(0, 0, 0, 0);
    const end = new Date(start);
    end.setDate(end.getDate() + 1);
    return (await this.store.listBetween(start.toISOString(), end.toISOString()))
      .filter((o) => o.status !== "CANCELLED");
  }
}