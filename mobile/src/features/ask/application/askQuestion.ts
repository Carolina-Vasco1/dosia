import type { ConnectivityMonitor } from "../../../shared/ports";
import type { KeyValueStore } from "../../today/ports";

export interface Warning {
  ingredients: string[];
  severity: "INFO" | "CAUTION" | "HIGH";
  text: string;
  sources: string[];
}

export interface Advice {
  answer: string;
  warnings: Warning[];
  disclaimer: string;
  withheld: boolean;
}

export interface AdviceRemote {
  ask(question: string): Promise<Advice>;
  activeWarnings(): Promise<Advice>;
}

export interface SpeechToText {
  listen(): Promise<string>;
}

export interface TextToSpeech {
  speak(text: string): void;
}

/** El dictado no existe en este entorno (p. ej. Expo Go). */
export class VoiceUnavailableError extends Error {}

const WARNINGS_KEY = "advice.activeWarnings";

export type AskResult =
  | { kind: "advice"; advice: Advice }
  | { kind: "offline"; cached: Advice | null };

export class AskQuestion {
  constructor(
    private remote: AdviceRemote,
    _net: ConnectivityMonitor,
    private kv: KeyValueStore,
  ) {}

  async execute(question: string): Promise<AskResult> {
    try {
      return { kind: "advice", advice: await this.remote.ask(question) };
    } catch {
      return { kind: "offline", cached: await this.cached() };
    }
  }

  /** Con servidor: precalcula y guarda las advertencias de los medicamentos actuales. */
  async refreshCachedWarnings(): Promise<Advice | null> {
    try {
      const advice = await this.remote.activeWarnings();
      await this.kv.set(WARNINGS_KEY, JSON.stringify(advice));
      return advice;
    } catch {
      return this.cached();
    }
  }

  async cached(): Promise<Advice | null> {
    const raw = await this.kv.get(WARNINGS_KEY);
    return raw ? (JSON.parse(raw) as Advice) : null;
  }
}