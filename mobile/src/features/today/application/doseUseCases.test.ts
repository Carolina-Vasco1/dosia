import assert from "node:assert/strict";
import { test } from "node:test";
import { filterUpcomingDoses } from "./upcomingDoses.ts";
import type { DoseOccurrence } from "../domain/doseOccurrence.ts";

const now = new Date("2026-12-07T19:58:00-05:00");

function occurrence(id: string, scheduledAt: string, status: DoseOccurrence["status"]): DoseOccurrence {
  return {
    id,
    patientId: "rosa",
    medicationName: id,
    doseLabel: "1 pastilla",
    scheduledAt,
    opensAt: scheduledAt,
    closesAt: scheduledAt,
    status,
    takenAt: null,
    timeliness: null,
    version: 0,
  };
}

test("lists every scheduled dose in the next 72 hours, ordered by time", async () => {
  const doses = [
    occurrence("past", "2026-12-08T00:00:00.000Z", "SCHEDULED"),
    occurrence("later", "2026-12-08T17:00:00.000Z", "SCHEDULED"),
    occurrence("taken", "2026-12-08T16:00:00.000Z", "TAKEN"),
    occurrence("earlier", "2026-12-08T15:00:00.000Z", "SCHEDULED"),
    occurrence("outside", "2026-12-11T02:00:00.000Z", "SCHEDULED"),
  ];

  assert.deepEqual(filterUpcomingDoses(doses, now).map((dose) => dose.id), ["earlier", "later"]);
});
