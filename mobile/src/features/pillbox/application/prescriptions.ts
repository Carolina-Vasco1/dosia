export interface PrescriptionItem { id: string; medication_name: string; quantity: string; unit: string; times: string[] }
export interface NewPrescriptionInput { name: string; time: string; quantity: number }

/** Output port hacia el backend. */
export interface PrescriptionsRemote {
  listPrescriptions(): Promise<PrescriptionItem[]>;
  addPrescription(input: NewPrescriptionInput): Promise<void>;
  removePrescription(id: string): Promise<void>;
}

export class InvalidPrescriptionError extends Error {}

export class ManagePrescriptions {
  constructor(private remote: PrescriptionsRemote) {}

  list() { return this.remote.listPrescriptions(); }
  remove(id: string) { return this.remote.removePrescription(id); }

  async add(input: NewPrescriptionInput): Promise<void> {
    const name = input.name.trim();
    const time = input.time.trim();
    if (!name) throw new InvalidPrescriptionError("Escribe el nombre de la pastilla.");
    if (!/^([01]?\d|2[0-3]):[0-5]\d$/.test(time)) throw new InvalidPrescriptionError("La hora debe tener el formato 14:00 (24 horas).");
    if (!(input.quantity > 0)) throw new InvalidPrescriptionError("La cantidad debe ser mayor que 0.");
    await this.remote.addPrescription({ name, time: time.padStart(5, "0"), quantity: input.quantity });
  }
}
