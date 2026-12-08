import { ConfirmDose, GetCurrentDose, GetNextDose, GetTodayDoses, GetUpcomingDoses } from "../features/today/application/doseUseCases";
import { SyncDoses } from "../features/today/application/syncDoses";
import { GetPillboxStatus } from "../features/pillbox/application/getPillboxStatus";
import { ManagePrescriptions } from "../features/pillbox/application/prescriptions";
import { AskQuestion } from "../features/ask/application/askQuestion";
import { systemClock } from "../shared/clock";
import { ApiClient } from "../infrastructure/http/apiClient";
import { SyncScheduler } from "../infrastructure/http/syncScheduler";
import { NetInfoMonitor } from "../infrastructure/connectivity/netInfoMonitor";
import { MedicationReminders } from "../infrastructure/notifications/medicationReminders";
import { openLocalDatabase, SqliteKeyValue, SqliteLocalStore } from "../infrastructure/sqlite/localDatabase";
import { ExpoSpeechToText, ExpoTextToSpeech } from "../infrastructure/speech/expoSpeech";
import * as Crypto from "expo-crypto";

export const API_URL = process.env.EXPO_PUBLIC_API_URL ?? "http://localhost:8000";
export const PATIENT_ID = process.env.EXPO_PUBLIC_PATIENT_ID ?? "rosa";
const PATIENT_NAME_KEY = "patient.name";

/** Composition root del móvil: único lugar donde se eligen los adaptadores. */
export async function buildContainer() {
  const store = new SqliteLocalStore(await openLocalDatabase());
  const kv = new SqliteKeyValue(store);
  const api = new ApiClient(API_URL, PATIENT_ID);
  const net = new NetInfoMonitor();
  const reminders = new MedicationReminders();

  const sync = new SyncDoses(store, store, kv, api, `sync.cursor.v2:${API_URL}:${PATIENT_ID}`);
  const scheduler = new SyncScheduler(sync, net);

  return {
    net, scheduler, reminders, apiUrl: API_URL,
    profile: {
      getName: async () => (await kv.get(PATIENT_NAME_KEY)) ?? "Rosa",
      saveName: (name: string) => kv.set(PATIENT_NAME_KEY, name),
    },
    getToday: new GetTodayDoses(store, systemClock),
    managePrescriptions: new ManagePrescriptions(api),
    confirmDose: new ConfirmDose(store, systemClock, () => Crypto.randomUUID(), scheduler),
    getCurrentDose: new GetCurrentDose(store, systemClock),
    getNextDose: new GetNextDose(store, systemClock),
    getPillboxStatus: new GetPillboxStatus(store, store, kv, api, net, systemClock),
    getUpcomingDoses: new GetUpcomingDoses(store, systemClock),
    askQuestion: new AskQuestion(api, net, kv),
    stt: new ExpoSpeechToText(),
    tts: new ExpoTextToSpeech(),
  };
}
export type AppContainer = Awaited<ReturnType<typeof buildContainer>>;
