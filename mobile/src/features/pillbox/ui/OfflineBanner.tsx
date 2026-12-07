import { StyleSheet, Text, View } from "react-native";
import { colors, fonts, sizes } from "../../../shared/theme";

export function OfflineBanner({ unsynced }: { unsynced: number }) {
  return (
    <View style={s.box} accessibilityRole="alert">
      <Text style={s.text}>
        <Text style={s.bold}>No hay internet. </Text>
        No te preocupes: tus tomas se guardan y se envían solas a tu familia.
        {unsynced > 0 ? ` (${unsynced} por enviar)` : ""}
      </Text>
    </View>
  );
}
const s = StyleSheet.create({
  box: { backgroundColor: colors.accentSoft, borderColor: colors.accent, borderWidth: 2, borderRadius: 20, padding: 18 },
  text: { fontFamily: fonts.body, fontSize: sizes.bodyMin + 2, color: "#6B4200" },
  bold: { fontFamily: fonts.bold },
});
