ALTER TABLE treatment_plan
    ADD COLUMN IF NOT EXISTS time_zone text;

UPDATE treatment_plan
SET time_zone = COALESCE(body ->> 'zone', 'America/Guayaquil')
WHERE time_zone IS NULL;

CREATE TABLE IF NOT EXISTS prescription_schedule (
    patient_id text NOT NULL REFERENCES treatment_plan(patient_id) ON DELETE CASCADE,
    prescription_id text NOT NULL,
    medication_name text NOT NULL,
    active_ingredient text NOT NULL,
    quantity numeric NOT NULL CHECK (quantity > 0),
    unit text NOT NULL,
    start_date date NOT NULL,
    end_date date,
    local_time time NOT NULL,
    active boolean NOT NULL DEFAULT true,
    PRIMARY KEY (patient_id, prescription_id, local_time),
    CHECK (end_date IS NULL OR end_date >= start_date)
);

CREATE INDEX IF NOT EXISTS ix_prescription_schedule_patient_active
    ON prescription_schedule (patient_id, active, start_date);

INSERT INTO prescription_schedule (
    patient_id, prescription_id, medication_name, active_ingredient, quantity,
    unit, start_date, end_date, local_time, active
)
SELECT
    plan.patient_id,
    prescription.value ->> 'id',
    prescription.value ->> 'name',
    COALESCE(prescription.value ->> 'ingredient', prescription.value ->> 'name'),
    (prescription.value ->> 'quantity')::numeric,
    prescription.value ->> 'unit',
    (prescription.value ->> 'start')::date,
    NULLIF(prescription.value ->> 'end', '')::date,
    schedule_time.local_time::time,
    COALESCE((prescription.value ->> 'active')::boolean, true)
FROM treatment_plan AS plan
CROSS JOIN LATERAL jsonb_array_elements(
    COALESCE(plan.body -> 'prescriptions', '[]'::jsonb)
) AS prescription(value)
CROSS JOIN LATERAL jsonb_array_elements_text(
    COALESCE(prescription.value -> 'times', '[]'::jsonb)
) AS schedule_time(local_time)
ON CONFLICT (patient_id, prescription_id, local_time) DO NOTHING;

ALTER TABLE treatment_plan
    ALTER COLUMN time_zone SET NOT NULL;

ALTER TABLE treatment_plan
    DROP COLUMN body;
