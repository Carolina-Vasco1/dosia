import { ConfirmDose, GetCurrentDose, GetNextDose, GetTodayDoses } from "../features/today/application/doseUseCases";
import { SyncDoses } from "../features/today/application/syncDoses";
import { GetPillboxStatus } from "../features/pillbox/application/getPillboxStatus";
import { ManagePrescriptions } from "../features/pillbox/application/prescriptions";
import { AskQuestion } from "../features/ask/application/askQuestion";
import { systemClock } from "../shared/clock";
import { ApiClient } from "../infrastructure/http/apiClient";
import { SyncScheduler } from "../infrastructure/http/syncScheduler";
import { NetInfoMonitor } from "../infrastructure/connectivity/netInfoMonitor";
import { openLocalDatabase, SqliteKeyValue, SqliteLocalStore } from "../infrastructure/sqlite/localDatabase";
import { ExpoSpeechToText, ExpoTextToSpeech } from "../infrastructure/speech/expoSpeech";
import * as Crypto from "expo-crypto";

export const API_URL = process.env.EXPO_PUBLIC_API_URL ?? "http://localhost:8000";
export const PATIENT_ID = process.env.EXPO_PUBLIC_PATIENT_ID ?? "rosa";

/** Composition root del móvil: único lugar donde se eligen los adaptadores. */
export async function buildContainer() {
  const store = new SqliteLocalStore(await openLocalDatabase());
  const kv = new SqliteKeyValue(store);
  const api = new ApiClient(API_URL, PATIENT_ID);
  const net = new NetInfoMonitor();

  const sync = new SyncDoses(store, store, kv, api);
  const scheduler = new SyncScheduler(sync, net);

  return {
    net, scheduler, apiUrl: API_URL,
    getToday: new GetTodayDoses(store, systemClock),
    managePrescriptions: new ManagePrescriptions(api),
    confirmDose: new ConfirmDose(store, systemClock, () => Crypto.randomUUID(), scheduler),
    getCurrentDose: new GetCurrentDose(store, systemClock),
    getNextDose: new GetNextDose(store, systemClock),
    getPillboxStatus: new GetPillboxStatus(store, store, kv, api, net, systemClock),
    askQuestion: new AskQuestion(api, net, kv),
    stt: new ExpoSpeechToText(),
    tts: new ExpoTextToSpeech(),
  };
}
export type AppContainer = Awaited<ReturnType<typeof buildContainer>>;
