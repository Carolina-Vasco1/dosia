// Réplica ligera del aggregate DoseOccurrence (mismas reglas que el backend).
export type OccurrenceStatus = "SCHEDULED" | "TAKEN" | "MISSED" | "CANCELLED";
export type IntakeSource = "APP" | "DEVICE" | "CAREGIVER";

export interface DoseOccurrence {
  id: string;
  patientId: string;
  medicationName: string;
  doseLabel: string;
  scheduledAt: string; // ISO UTC
  opensAt: string;
  closesAt: string;
  status: OccurrenceStatus;
  takenAt: string | null;
  timeliness: string | null;
  version: number;
}

export interface OutboxItem {
  confirmationId: string;
  occurrenceId: string;
  takenAt: string;
  source: IntakeSource;
  state: "PENDING" | "SYNCED" | "REJECTED";
  attempts: number;
}

const FUTURE_TOLERANCE_MS = 5 * 60 * 1000;

export class FutureTakenAtError extends Error {}

/** Confirma localmente. Idempotente: si ya está TAKEN no cambia nada. */
export function confirmLocally(
  occ: DoseOccurrence, takenAt: Date, now: Date,
): { occurrence: DoseOccurrence; changed: boolean } {
  if (takenAt.getTime() > now.getTime() + FUTURE_TOLERANCE_MS) throw new FutureTakenAtError("taken_at en el futuro");
  if (occ.status === "TAKEN") return { occurrence: occ, changed: false };
  return {
    occurrence: { ...occ, status: "TAKEN", takenAt: takenAt.toISOString(), timeliness: classify(occ, takenAt) },
    changed: true,
  };
}

export function classify(occ: DoseOccurrence, takenAt: Date): "EARLY" | "ON_TIME" | "LATE" {
  const t = takenAt.getTime();
  if (t < Date.parse(occ.opensAt)) return "EARLY";
  if (t > Date.parse(occ.closesAt)) return "LATE";
  return "ON_TIME";
}

export const isCurrent = (o: DoseOccurrence, now: Date) =>
  o.status === "SCHEDULED"
  && Date.parse(o.scheduledAt) <= now.getTime()
  && now.getTime() <= Date.parse(o.closesAt);
