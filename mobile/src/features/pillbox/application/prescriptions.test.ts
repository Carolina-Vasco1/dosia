import assert from "node:assert/strict";
import { test } from "node:test";
import {
  InvalidPrescriptionError,
  ManagePrescriptions,
  type NewPrescriptionInput,
  type PrescriptionItem,
  type PrescriptionsRemote,
} from "./prescriptions.ts";

class MemoryPrescriptions implements PrescriptionsRemote {
  saved: NewPrescriptionInput[] = [];
  updated: { id: string; input: NewPrescriptionInput }[] = [];
  async listPrescriptions(): Promise<PrescriptionItem[]> { return []; }
  async addPrescription(input: NewPrescriptionInput): Promise<void> { this.saved.push(input); }
  async updatePrescription(id: string, input: NewPrescriptionInput): Promise<void> {
    this.updated.push({ id, input });
  }
  async removePrescription(): Promise<void> {}
}

test("normalizes hour-only input and supports editing prescriptions", async () => {
  const remote = new MemoryPrescriptions();
  const prescriptions = new ManagePrescriptions(remote);
  const input = { name: " Losartán ", times: ["14", "8:00"], quantity: 1 };

  await prescriptions.add(input);
  await prescriptions.update("rx-1", input);

  assert.deepEqual(remote.saved[0], {
    name: "Losartán",
    times: ["14:00", "08:00"],
    quantity: 1,
    unit: "pastilla",
  });
  assert.deepEqual(remote.updated[0], {
    id: "rx-1",
    input: remote.saved[0],
  });
});

test("rejects invalid time and quantity values", () => {
  const prescriptions = new ManagePrescriptions(new MemoryPrescriptions());
  assert.throws(
    () => prescriptions.add({ name: "Losartán", times: ["24"], quantity: 1 }),
    InvalidPrescriptionError,
  );
  assert.throws(
    () => prescriptions.add({ name: "Losartán", times: ["14:00"], quantity: 0 }),
    InvalidPrescriptionError,
  );
});

test("keeps a valid start date and rejects impossible calendar dates", async () => {
  const remote = new MemoryPrescriptions();
  const prescriptions = new ManagePrescriptions(remote);

  await prescriptions.add({
    name: "Losartán",
    times: ["14:00"],
    quantity: 1,
    start: "2026-12-08",
  });

  assert.equal(remote.saved[0].start, "2026-12-08");
  assert.throws(
    () => prescriptions.add({
      name: "Losartán",
      times: ["14:00"],
      quantity: 1,
      start: "2026-02-30",
    }),
    InvalidPrescriptionError,
  );
});
