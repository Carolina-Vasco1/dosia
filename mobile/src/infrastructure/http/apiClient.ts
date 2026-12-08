import type { Advice, AdviceRemote } from "../../features/ask/application/askQuestion";
import type { PillboxRemote, RemotePillbox } from "../../features/pillbox/application/getPillboxStatus";
import type { NewPrescriptionInput, PrescriptionItem, PrescriptionsRemote } from "../../features/pillbox/application/prescriptions";
import type { PushResult, SyncRemote } from "../../features/today/application/syncDoses";
import type { DoseOccurrence, OutboxItem } from "../../features/today/domain/doseOccurrence";

type ApiDose = {
  id: string; patient_id: string; medication_name: string; dose_label: string; scheduled_at: string;
  opens_at: string; closes_at: string; status: DoseOccurrence["status"]; taken_at: string | null;
  timeliness: string | null; version: number;
};

const mapDose = (d: ApiDose): DoseOccurrence => ({
  id: d.id, patientId: d.patient_id, medicationName: d.medication_name, doseLabel: d.dose_label,
  scheduledAt: d.scheduled_at, opensAt: d.opens_at, closesAt: d.closes_at, status: d.status,
  takenAt: d.taken_at, timeliness: d.timeliness, version: d.version,
});

/** Adaptador HTTP: implementa SyncRemote, PillboxRemote y AdviceRemote. */
export class ApiClient implements SyncRemote, PillboxRemote, AdviceRemote, PrescriptionsRemote {
  constructor(private baseUrl: string, private patientId: string, private timeoutMs = 8000) {}

  private async request<T>(path: string, init?: RequestInit, timeoutMs = this.timeoutMs): Promise<T> {
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), timeoutMs);
    try {
      const res = await fetch(this.baseUrl + path, {
        ...init, signal: ctrl.signal, headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
      });
      if (!res.ok) {
        const detail = await res.text();
        throw new Error(`HTTP ${res.status}${detail ? `: ${detail}` : ""}`);
      }
      return (await res.json()) as T;
    } finally { clearTimeout(timer); }
  }

  async pushConfirmations(items: OutboxItem[]): Promise<PushResult[]> {
    const body = { items: items.map((i) => ({
      occurrence_id: i.occurrenceId, confirmation_id: i.confirmationId, taken_at: i.takenAt, source: i.source })) };
    const res = await this.request<{ results: { confirmation_id: string; outcome: PushResult["outcome"]; retry: boolean }[] }>(
      "/sync/doses", { method: "POST", body: JSON.stringify(body) });
    return res.results.map((r) => ({ confirmationId: r.confirmation_id, outcome: r.outcome, retry: r.retry }));
  }

  async pullChanges(cursor: number) {
    const res = await this.request<{ cursor: number; occurrences: ApiDose[] }>(
      `/sync/changes?patient_id=${encodeURIComponent(this.patientId)}&cursor=${cursor}`);
    return { cursor: res.cursor, occurrences: res.occurrences.map(mapDose) };
  }

  async fetch(): Promise<RemotePillbox> {
    const r = await this.request<{
      message: string;
      battery_percent: number | null;
      autonomy_days: number | null;
      jammed: boolean;
    }>(
      `/patients/${this.patientId}/pillbox`);
    return {
      message: r.message,
      batteryPercent: r.battery_percent,
      autonomyDays: r.autonomy_days,
      jammed: r.jammed,
    };
  }

  ask(question: string): Promise<Advice> {
    return this.request<Advice>("/advice/ask", { method: "POST", body: JSON.stringify({ patient_id: this.patientId, question }) });
  }
  activeWarnings(): Promise<Advice> {
    return this.request<Advice>(`/patients/${this.patientId}/advice/warnings`);
  }

  async listPrescriptions(): Promise<PrescriptionItem[]> {
    const r = await this.request<{ prescriptions: PrescriptionItem[] }>(`/patients/${this.patientId}/prescriptions`);
    return r.prescriptions;
  }
  async addPrescription(input: NewPrescriptionInput): Promise<void> {
    await this.request(`/patients/${this.patientId}/prescriptions`, {
      method: "POST",
      body: JSON.stringify({
        medication_name: input.name, quantity: input.quantity, unit: input.unit, local_times: input.times,
        start: input.start, end: input.end,
      }),
    }, 60_000);
  }
  async updatePrescription(id: string, input: NewPrescriptionInput): Promise<void> {
    await this.request(`/patients/${this.patientId}/prescriptions/${encodeURIComponent(id)}`, {
      method: "PUT",
      body: JSON.stringify({
        medication_name: input.name, quantity: input.quantity, unit: input.unit, local_times: input.times,
        start: input.start, end: input.end,
      }),
    }, 60_000);
  }
  async removePrescription(id: string): Promise<void> {
    await this.request(
      `/patients/${this.patientId}/prescriptions/${encodeURIComponent(id)}`,
      { method: "DELETE" },
      60_000,
    );
  }
}
