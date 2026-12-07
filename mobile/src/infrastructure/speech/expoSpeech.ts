import * as Speech from "expo-speech";
import { VoiceUnavailableError, type SpeechToText, type TextToSpeech } from "../../features/ask/application/askQuestion";

export class ExpoSpeechToText implements SpeechToText {
  async listen(): Promise<string> {
    // Carga diferida: en Expo Go este modulo nativo no existe y no debe romper la app al arrancar.
    let mod: typeof import("expo-speech-recognition").ExpoSpeechRecognitionModule;
    try {
      mod = (await import("expo-speech-recognition")).ExpoSpeechRecognitionModule;
      if (!mod) throw new Error("sin modulo");
    } catch {
      throw new VoiceUnavailableError("Voz no disponible en Expo Go");
    }
    const perm = await mod.requestPermissionsAsync();
    if (!perm.granted) throw new Error("Sin permiso de microfono");
    return new Promise<string>((resolve, reject) => {
      const subs: { remove(): void }[] = [];
      const done = () => subs.forEach((s) => s.remove());
      subs.push(mod.addListener("result", (e) => {
        if (e.isFinal) { done(); resolve(e.results[0]?.transcript ?? ""); }
      }));
      subs.push(mod.addListener("error", (e) => { done(); reject(new Error(e.message)); }));
      mod.start({ lang: "es-EC", interimResults: false });
    });
  }
}

export class ExpoTextToSpeech implements TextToSpeech {
  speak(text: string) { Speech.stop(); Speech.speak(text, { language: "es-EC", rate: 0.9 }); }
}
