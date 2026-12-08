import type { Clock } from "../../../shared/clock";
import type { ConnectivityMonitor } from "../../../shared/ports";
import type { DoseStore, KeyValueStore, OutboxStore } from "../../today/ports";

export interface RemotePillbox {
  batteryPercent: number | null;
  autonomyDays: number | null;
  message: string;
  jammed: boolean;
}
export interface PillboxRemote { fetch(): Promise<RemotePillbox> }

export interface PillboxView {
  message: string;
  autonomyDays: number | null;
  pendingToday: number;
  offline: boolean;
  unsyncedRecords: number;
  jammed: boolean;
}

const CACHE_KEY = "pillbox.last";

export class GetPillboxStatus {
  constructor(
    private store: DoseStore, private outbox: OutboxStore, private kv: KeyValueStore,
    private remote: PillboxRemote, private net: ConnectivityMonitor, private clock: Clock,
  ) {}

  async execute(): Promise<PillboxView> {
    // "Sin conexión" = no se pudo hablar con NUESTRO servidor (un Wi-Fi sin internet también cuenta).
    let info: RemotePillbox | null = null;
    let reachable = false;
    try { info = await this.remote.fetch(); await this.kv.set(CACHE_KEY, JSON.stringify(info)); reachable = true; }
    catch { const raw = await this.kv.get(CACHE_KEY); info = raw ? JSON.parse(raw) : null; }

    const now = this.clock.now();
    const endOfDay = new Date(now); endOfDay.setHours(24, 0, 0, 0);     // medianoche LOCAL del dispositivo
    const pendingToday = await this.store.countPendingBetween(now.toISOString(), endOfDay.toISOString());
    return {
      message: info?.message ?? "Todo está bien",
      autonomyDays: info?.autonomyDays ?? null,
      pendingToday, offline: !reachable, unsyncedRecords: await this.outbox.pendingCount(),
      jammed: info?.jammed ?? false,
    };
  }
}
