import type { DoseOccurrence } from "../domain/doseOccurrence";

const UPCOMING_HORIZON_MS = 72 * 60 * 60 * 1000;

export function filterUpcomingDoses(doses: DoseOccurrence[], now: Date): DoseOccurrence[] {
  const nowMs = now.getTime();
  const horizon = nowMs + UPCOMING_HORIZON_MS;
  return doses
    .filter((dose) => {
      const scheduledAt = Date.parse(dose.scheduledAt);
      return dose.status === "SCHEDULED" && scheduledAt > nowMs && scheduledAt <= horizon;
    })
    .sort((a, b) => Date.parse(a.scheduledAt) - Date.parse(b.scheduledAt));
}
