import assert from "node:assert/strict";
import { test } from "node:test";
import { confirmLocally, FutureTakenAtError, type DoseOccurrence } from "./doseOccurrence.ts";

const occ: DoseOccurrence = {
  id: "a", patientId: "rosa", medicationName: "Losartán", doseLabel: "1 pastilla",
  scheduledAt: "2026-12-02T19:00:00.000Z", opensAt: "2026-12-02T18:30:00.000Z", closesAt: "2026-12-02T21:00:00.000Z",
  status: "SCHEDULED", takenAt: null, timeliness: null, version: 0,
};

test("confirmar es idempotente", () => {
  const now = new Date("2026-12-02T19:05:00.000Z");
  const first = confirmLocally(occ, now, now);
  assert.equal(first.changed, true);
  assert.equal(first.occurrence.timeliness, "ON_TIME");
  assert.equal(confirmLocally(first.occurrence, now, now).changed, false);
});

test("rechaza taken_at en el futuro", () => {
  const now = new Date("2026-12-02T19:00:00.000Z");
  assert.throws(() => confirmLocally(occ, new Date("2026-12-02T20:00:00.000Z"), now), FutureTakenAtError);
});

test("la tardía se acepta y se marca LATE", () => {
  const now = new Date("2026-12-02T22:00:00.000Z");
  assert.equal(confirmLocally(occ, now, now).occurrence.timeliness, "LATE");
});
