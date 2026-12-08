import type { ConnectivityMonitor } from "../../shared/ports";
import type { SyncDoses } from "../../features/today/application/syncDoses";
import type { SyncTrigger } from "../../features/today/application/doseUseCases";

/** Dispara la sincronización: al volver la red, tras cada confirmación y periódicamente (con backoff).
 *  Intenta SIEMPRE contra el servidor: un Wi-Fi sin internet puede igualmente alcanzar el backend local. */
export class SyncScheduler implements SyncTrigger {
  private timer: ReturnType<typeof setTimeout> | null = null;
  private failures = 0;
  private unsubscribe: (() => void) | null = null;
  private listeners = new Set<() => void>();
  lastError: string | null = null;
  lastOkAt: Date | null = null;

  constructor(private sync: SyncDoses, private net: ConnectivityMonitor, private intervalMs = 30_000) {}

  start() {
    this.unsubscribe = this.net.subscribe((online) => { if (online) this.kick(); });
    this.schedule(0);
  }
  stop() { this.unsubscribe?.(); if (this.timer) clearTimeout(this.timer); }
  onSynced(cb: () => void) { this.listeners.add(cb); return () => { this.listeners.delete(cb); }; }
  kick() { this.failures = 0; this.schedule(0); }
  async syncNow(): Promise<boolean> {
    if (this.timer) clearTimeout(this.timer);
    await this.tick();
    return this.lastError === null;
  }

  private schedule(delay: number) {
    if (this.timer) clearTimeout(this.timer);
    this.timer = setTimeout(() => void this.tick(), delay);
  }

  private async tick() {
    let next = this.intervalMs;
    try {
      const r = await this.sync.execute();
      this.failures = 0;
      this.lastError = null;
      this.lastOkAt = new Date();
      if (r.pushed || r.pulled) this.listeners.forEach((l) => l());
    } catch (e) {
      this.failures++;
      this.lastError = e instanceof Error ? e.message : String(e);
      next = Math.min(this.intervalMs * 2 ** this.failures, 5 * 60_000); // backoff exponencial (máx. 5 min)
      this.listeners.forEach((l) => l());
    }
    this.schedule(next);
  }
}
