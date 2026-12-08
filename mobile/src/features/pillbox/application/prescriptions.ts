export interface PrescriptionItem {
  id: string;
  medication_name: string;
  quantity: string;
  unit: string;
  times: string[];
  start: string;
  end: string | null;
}
export interface NewPrescriptionInput {
  name: string;
  times: string[];
  quantity: number;
  unit?: string;
  start?: string;
  end?: string | null;
}

/** Output port hacia el backend. */
export interface PrescriptionsRemote {
  listPrescriptions(): Promise<PrescriptionItem[]>;
  addPrescription(input: NewPrescriptionInput): Promise<void>;
  updatePrescription(id: string, input: NewPrescriptionInput): Promise<void>;
  removePrescription(id: string): Promise<void>;
}

export class InvalidPrescriptionError extends Error {}

export class ManagePrescriptions {
  private readonly remote: PrescriptionsRemote;

  constructor(remote: PrescriptionsRemote) {
    this.remote = remote;
  }

  list() { return this.remote.listPrescriptions(); }
  remove(id: string) { return this.remote.removePrescription(id); }

  add(input: NewPrescriptionInput): Promise<void> {
    return this.remote.addPrescription(this.validate(input));
  }

  update(id: string, input: NewPrescriptionInput): Promise<void> {
    return this.remote.updatePrescription(id, this.validate(input));
  }

  private validate(input: NewPrescriptionInput): NewPrescriptionInput {
    const name = input.name.trim();
    if (!name) throw new InvalidPrescriptionError("Escribe el nombre de la pastilla.");
    if (input.times.length === 0 || input.times.length > 12) {
      throw new InvalidPrescriptionError("Agrega entre 1 y 12 horarios.");
    }
    const times = input.times.map((value) => {
      const time = value.trim();
      const hourOnly = /^(\d{1,2})$/.exec(time);
      const withMinutes = /^(\d{1,2}):([0-5]\d)$/.exec(time);
      const hour = Number(hourOnly?.[1] ?? withMinutes?.[1]);
      if (!Number.isInteger(hour) || hour < 0 || hour > 23) {
        throw new InvalidPrescriptionError("La hora debe tener el formato 14:00 (24 horas).");
      }
      if (hourOnly) return `${String(hour).padStart(2, "0")}:00`;
      if (withMinutes) return `${String(hour).padStart(2, "0")}:${withMinutes[2]}`;
      throw new InvalidPrescriptionError("La hora debe tener el formato 14:00 (24 horas).");
    });
    if (!(input.quantity > 0)) throw new InvalidPrescriptionError("La cantidad debe ser mayor que 0.");
    if (input.start !== undefined && !isIsoDate(input.start)) {
      throw new InvalidPrescriptionError("Elige una fecha de inicio válida.");
    }
    if (input.end && !isIsoDate(input.end)) {
      throw new InvalidPrescriptionError("La fecha final del tratamiento no es válida.");
    }
    if (input.start && input.end && input.end < input.start) {
      throw new InvalidPrescriptionError("La fecha final no puede ser anterior a la fecha de inicio.");
    }
    return { ...input, name, times, unit: input.unit ?? "pastilla" };
  }
}

function isIsoDate(value: string): boolean {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const parsed = new Date(`${value}T00:00:00.000Z`);
  return Number.isFinite(parsed.getTime()) && parsed.toISOString().slice(0, 10) === value;
}
