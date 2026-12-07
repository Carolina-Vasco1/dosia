import { StyleSheet, Text, View } from "react-native";
import { Ionicons } from "@expo/vector-icons";
import { colors, fonts, sizes } from "../../../shared/theme";
import type { Advice } from "../application/askQuestion";

export function WarningCard({
  advice,
  note,
  onlyWarnings = false,
}: {
  advice: Advice;
  note?: string;
  onlyWarnings?: boolean;
}) {
  const top = advice.warnings[0];
  const danger = top?.severity === "HIGH";
  const mainText = onlyWarnings
    ? top?.text ?? advice.answer
    : advice.answer || top?.text || "";

  return (
    <View style={[s.card, danger ? s.danger : s.caution]} accessibilityRole="alert">
      <View style={s.row}>
        <Ionicons
          name="warning-outline"
          size={30}
          color={danger ? "#8E1B1B" : "#6B4200"}
        />
        <Text style={[s.head, { color: danger ? "#8E1B1B" : "#6B4200" }]}>
          {onlyWarnings ? (top ? "Aviso de tus pastillas" : "Información") : "Respuesta"}
        </Text>
      </View>

      {mainText ? <Text style={s.body}>{mainText}</Text> : null}

      {!onlyWarnings &&
        advice.warnings.map((w, idx) => (
          <View key={`${w.text}-${idx}`} style={s.warnBox}>
            <Text style={s.warnTitle}>
              {w.severity === "HIGH" ? "Precaución alta" : "Precaución"}
            </Text>
            <Text style={s.warnText}>{w.text}</Text>
          </View>
        ))}

      <Text style={s.small}>{advice.disclaimer}</Text>
      {note ? <Text style={s.small}>{note}</Text> : null}
    </View>
  );
}

const s = StyleSheet.create({
  card: { borderRadius: 20, borderWidth: 2, padding: 18, gap: 8 },
  danger: { backgroundColor: colors.alertSoft, borderColor: colors.alert },
  caution: { backgroundColor: colors.accentSoft, borderColor: colors.accent },
  row: { flexDirection: "row", alignItems: "center", gap: 8 },
  head: { fontFamily: fonts.title, fontSize: sizes.h3 },
  body: { fontFamily: fonts.body, fontSize: sizes.body, color: colors.text },
  warnBox: {
    marginTop: 4,
    padding: 10,
    borderRadius: 12,
    backgroundColor: "rgba(255,255,255,0.65)",
    gap: 4,
  },
  warnTitle: { fontFamily: fonts.bold, fontSize: sizes.bodyMin + 1, color: "#6B4200" },
  warnText: { fontFamily: fonts.body, fontSize: sizes.bodyMin + 1, color: colors.text },
  small: { fontFamily: fonts.body, fontSize: sizes.bodyMin, color: "#4A5A6A" },
});