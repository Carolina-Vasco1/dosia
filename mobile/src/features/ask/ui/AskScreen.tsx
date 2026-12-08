import { useEffect, useState } from "react";
import {
  ActivityIndicator,
  KeyboardAvoidingView,
  Pressable,
  Platform,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from "react-native";
import { Ionicons } from "@expo/vector-icons";
import { useApp } from "../../../composition/AppContext";
import { colors, fonts, sizes } from "../../../shared/theme";
import { Screen } from "../../../shared/ui/Screen";
import { VoiceUnavailableError, type Advice } from "../application/askQuestion";
import { WarningCard } from "./WarningCard";

export function AskScreen() {
  const { askQuestion, stt, tts } = useApp();
  const [queryAdvice, setQueryAdvice] = useState<Advice | null>(null);
  const [backgroundWarnings, setBackgroundWarnings] = useState<Advice | null>(null);
  const [note, setNote] = useState<string | undefined>();
  const [text, setText] = useState("");
  const [listening, setListening] = useState(false);
  const [thinking, setThinking] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  useEffect(() => {
    void askQuestion.refreshCachedWarnings().then((a) => {
      if (a?.warnings.length) {
        setBackgroundWarnings(a);
      }
    });
  }, [askQuestion]);

  const ask = async (question: string) => {
    const q = question.trim();
    if (!q) return;
    setMessage(null);
    setThinking(true);
    try {
      const res = await askQuestion.execute(q);
      if (res.kind === "offline") {
        setNote("No pude conectar con el servidor: te muestro las advertencias guardadas.");
        if (res.cached) {
          setQueryAdvice(res.cached);
        } else {
          setMessage("Sin conexión y sin advertencias guardadas todavía.");
        }
      } else {
        setNote(undefined);
        setQueryAdvice(res.advice);
        const spokenText = res.advice.answer || res.advice.warnings[0]?.text || "";
        if (spokenText) {
          tts.speak(`${spokenText} Consulta a tu médico antes de tomarlo.`);
        }
      }
    } finally {
      setThinking(false);
    }
  };

  const onMic = async () => {
    setMessage(null);
    try {
      setListening(true);
      const spoken = await stt.listen();
      setListening(false);
      setText(spoken);
      await ask(spoken);
    } catch (e) {
      setMessage(
        e instanceof VoiceUnavailableError
          ? "El dictado por voz no funciona en Expo Go. Escribe tu pregunta aquí abajo."
          : "No pude escucharte. Inténtalo otra vez o escribe tu pregunta.",
      );
    } finally {
      setListening(false);
    }
  };

  return (
    <Screen>
      <KeyboardAvoidingView
        style={s.keyboardArea}
        behavior={Platform.OS === "ios" ? "padding" : "height"}
      >
        <ScrollView
          contentContainerStyle={s.content}
          keyboardShouldPersistTaps="handled"
          keyboardDismissMode={Platform.OS === "ios" ? "interactive" : "on-drag"}
        >
          <Text style={s.title} accessibilityRole="header">
            Preguntar
          </Text>

          <View style={s.micArea}>
            <Pressable
              onPress={onMic}
              disabled={listening || thinking}
              accessibilityRole="button"
              accessibilityLabel="Tocar y preguntar sobre tus pastillas"
              style={[
                s.mic,
                thinking && { opacity: 0.5 },
                listening && { backgroundColor: colors.alert },
              ]}
            >
              {thinking ? (
                <ActivityIndicator color="#fff" size="large" />
              ) : (
                <Ionicons name="mic" size={64} color="#fff" />
              )}
            </Pressable>
            <Text style={s.label}>
              {listening ? "Te escucho…" : "Toca y pregunta\nsobre tus pastillas"}
            </Text>
          </View>

          <Text style={s.or}>O escribe tu pregunta</Text>
          <View style={s.inputRow}>
            <TextInput
              style={s.input}
              value={text}
              onChangeText={setText}
              placeholder="¿Qué es o para qué sirve una pastilla?"
              returnKeyType="send"
              blurOnSubmit
              multiline
              maxLength={500}
              textAlignVertical="top"
              onSubmitEditing={() => void ask(text)}
            />
            <Pressable
              onPress={() => void ask(text)}
              disabled={thinking}
              accessibilityRole="button"
              accessibilityLabel="Enviar pregunta"
              style={s.send}
            >
              <Ionicons name="send" size={26} color="#fff" />
            </Pressable>
          </View>

          {message && <Text style={s.message}>{message}</Text>}
          {queryAdvice ? (
            <WarningCard advice={queryAdvice} note={note} />
          ) : (
            backgroundWarnings && <WarningCard advice={backgroundWarnings} onlyWarnings />
          )}
        </ScrollView>
      </KeyboardAvoidingView>
    </Screen>
  );
}

const s = StyleSheet.create({
  keyboardArea: { flex: 1 },
  content: { padding: 20, gap: 18, paddingBottom: 40, flexGrow: 1 },
  title: { fontFamily: fonts.title, fontSize: sizes.h1, color: colors.text },
  message: {
    fontFamily: fonts.body,
    fontSize: sizes.bodyMin + 2,
    color: "#8E1B1B",
    backgroundColor: colors.alertSoft,
    borderRadius: 14,
    padding: 14,
  },
  micArea: { alignItems: "center", gap: 14, marginTop: 10 },
  mic: {
    width: 140,
    height: 140,
    borderRadius: 70,
    backgroundColor: colors.primary,
    alignItems: "center",
    justifyContent: "center",
  },
  label: { fontFamily: fonts.bold, fontSize: sizes.body, color: colors.text, textAlign: "center" },
  or: { fontFamily: fonts.bold, fontSize: sizes.bodyMin + 2, color: "#4A5A6A", textAlign: "center" },
  inputRow: { flexDirection: "row", gap: 10 },
  input: {
    flex: 1,
    minHeight: 58,
    backgroundColor: colors.white,
    borderRadius: 14,
    borderWidth: 2,
    borderColor: "#E3E9E8",
    paddingHorizontal: 16,
    paddingVertical: 12,
    fontFamily: fonts.body,
    fontSize: sizes.body,
    color: colors.text,
  },
  send: {
    width: 64,
    borderRadius: 14,
    backgroundColor: colors.primary,
    alignItems: "center",
    justifyContent: "center",
  },
});