import { StyleSheet, Text, View } from "react-native";
import { Ionicons } from "@expo/vector-icons";
import { colors, fonts, sizes } from "../../../shared/theme";
import type { Advice } from "../application/askQuestion";

export function WarningCard({ advice, note }: { advice: Advice; note?: string }) {
  const top = advice.warnings[0];
  const danger = top?.severity === "HIGH";
  return (
    <View style={[s.card, danger ? s.danger : s.caution]} accessibilityRole="alert">
      <View style={s.row}>
        <Ionicons name="warning-outline" size={30} color={danger ? "#8E1B1B" : "#6B4200"} />
        <Text style={[s.head, { color: danger ? "#8E1B1B" : "#6B4200" }]}>{top ? "Cuidado" : "Información"}</Text>
      </View>
      <Text style={s.body}>{top ? top.text : advice.answer}</Text>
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
  small: { fontFamily: fonts.body, fontSize: sizes.bodyMin, color: "#4A5A6A" },
});
