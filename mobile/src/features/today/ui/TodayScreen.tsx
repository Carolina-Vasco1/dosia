import { useCallback, useEffect, useState } from "react";
import { ActivityIndicator, Pressable, RefreshControl, ScrollView, StyleSheet, Text, View } from "react-native";
import { useFocusEffect } from "@react-navigation/native";
import { Ionicons } from "@expo/vector-icons";
import { useApp } from "../../../composition/AppContext";
import { formatLocalDateTime, formatLocalTime } from "../../../shared/format";
import { colors, fonts, sizes } from "../../../shared/theme";
import { Screen } from "../../../shared/ui/Screen";
import type { DoseOccurrence } from "../domain/doseOccurrence";

export function TodayScreen() {
  const { getCurrentDose, getToday, getUpcomingDoses, confirmDose, scheduler, profile } = useApp();
  const [patientName, setPatientName] = useState("Rosa");
  const [current, setCurrent] = useState<DoseOccurrence | null>(null);
  const [today, setToday] = useState<DoseOccurrence[]>([]);
  const [upcoming, setUpcoming] = useState<DoseOccurrence[]>([]);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(async () => {
    const [cur, list, future] = await Promise.all([
      getCurrentDose.execute(),
      getToday.execute(),
      getUpcomingDoses.execute(),
    ]);
    const activeToday = list.filter((o) => o.status !== "CANCELLED");
    setCurrent(cur && cur.status !== "CANCELLED" ? cur : null);
    setToday(activeToday);
    setUpcoming(future);
    setLoading(false);
  }, [getCurrentDose, getToday, getUpcomingDoses]);

  const refresh = useCallback(async () => {
    await scheduler.syncNow();
    await load();
  }, [load, scheduler]);

  useEffect(() => {
    void profile.getName().then(setPatientName);
    void refresh();
    const t = setInterval(() => void refresh(), 15_000);
    const off = scheduler.onSynced(() => {
      void load();
    });
    return () => {
      clearInterval(t);
      off();
    };
  }, [load, profile, refresh, scheduler]);

  useFocusEffect(
    useCallback(() => {
      void profile.getName().then(setPatientName);
      void refresh();
    }, [profile, refresh]),
  );

  const onRefresh = useCallback(async () => {
    setRefreshing(true);
    try {
      await refresh();
    } finally {
      setRefreshing(false);
    }
  }, [refresh]);

  const onConfirm = async () => {
    if (!current || busy) return;
    setBusy(true);
    try {
      await confirmDose.execute(current.id);
      setDone(true);
      await load();
      setTimeout(() => setDone(false), 4000);
    } finally {
      setBusy(false);
    }
  };

  const upcomingAfterToday = upcoming.filter((dose) =>
    !today.some((todayDose) => todayDose.id === dose.id));

  if (loading) {
    return (
      <Screen>
        <View style={s.center}>
          <ActivityIndicator size="large" color={colors.primary} />
        </View>
      </Screen>
    );
  }

  return (
    <Screen>
      <ScrollView
        contentContainerStyle={s.content}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} />}
      >
        <Text style={s.title} accessibilityRole="header">
          Hola, {patientName}
        </Text>

        <View style={[s.card, current && s.cardActive]}>
          {current ? (
            <>
              <Text style={s.kicker}>Es hora de tu pastilla</Text>
              <View style={s.iconWrap}>
                <Ionicons name="medical" size={44} color="#8A4B00" />
              </View>
              <Text style={s.med}>{current.medicationName}</Text>
              <Text style={s.detail}>
                {current.doseLabel} · {formatLocalTime(current.scheduledAt)}
              </Text>
              <Pressable
                onPress={onConfirm}
                disabled={busy}
                accessibilityRole="button"
                accessibilityLabel={`Ya tomé ${current.medicationName}`}
                style={({ pressed }) => [s.button, pressed && { opacity: 0.85 }]}
              >
                <Ionicons name="checkmark" size={30} color="#fff" />
                <Text style={s.buttonText}>Ya la tomé</Text>
              </Pressable>
            </>
          ) : (
            <>
              <Ionicons
                name={done ? "checkmark-circle" : "happy-outline"}
                size={64}
                color={colors.primary}
              />
              <Text style={s.med}>
                {done
                  ? "¡Listo, anotado!"
                  : upcoming.length
                  ? "No hay una toma pendiente ahora"
                  : "No hay pastillas programadas"}
              </Text>
              {!done && today.length === 0 && upcoming.length === 0 && (
                <Text style={s.hint}>Agrega tus pastillas en la pestaña Pastillero.</Text>
              )}
            </>
          )}
        </View>

        {today.length > 0 && (
          <View style={s.list}>
            <Text style={s.listTitle}>Tus tomas de hoy</Text>
            {today.map((o) => (
              <View key={o.id} style={s.row}>
                <Ionicons
                  name={
                    o.status === "TAKEN"
                      ? "checkmark-circle"
                      : o.status === "MISSED"
                      ? "close-circle"
                      : "time-outline"
                  }
                  size={30}
                  color={
                    o.status === "TAKEN"
                      ? colors.primary
                      : o.status === "MISSED"
                      ? colors.alert
                      : "#4A5A6A"
                  }
                />
                <View style={{ flex: 1 }}>
                  <Text style={s.rowMed}>{o.medicationName}</Text>
                  <Text style={s.rowSub}>
                    {formatLocalTime(o.scheduledAt)} ·{" "}
                    {o.status === "TAKEN"
                      ? "Tomada"
                      : o.status === "MISSED"
                      ? "No registrada"
                      : "Pendiente"}
                  </Text>
                </View>
              </View>
            ))}
          </View>
        )}

        {upcomingAfterToday.length > 0 && (
          <View style={s.list}>
            <Text style={s.listTitle}>Próximas tomas después de hoy</Text>
            {upcomingAfterToday.map((o) => (
              <View key={o.id} style={s.row}>
                <Ionicons name="time-outline" size={30} color="#4A5A6A" />
                <View style={{ flex: 1 }}>
                  <Text style={s.rowMed}>{o.medicationName}</Text>
                  <Text style={s.rowSub}>
                    {o.doseLabel} · {formatLocalDateTime(o.scheduledAt)}
                  </Text>
                </View>
              </View>
            ))}
          </View>
        )}
      </ScrollView>
    </Screen>
  );
}

const s = StyleSheet.create({
  content: { padding: 20, gap: 18, paddingBottom: 40 },
  center: { flex: 1, alignItems: "center", justifyContent: "center" },
  title: { fontFamily: fonts.title, fontSize: sizes.h1, color: colors.text },
  card: {
    backgroundColor: colors.white,
    borderRadius: 24,
    padding: 24,
    alignItems: "center",
    gap: 14,
    borderWidth: 2,
    borderColor: "#E3E9E8",
  },
  cardActive: { borderColor: colors.accent },
  kicker: { fontFamily: fonts.bold, fontSize: sizes.body, color: "#8A4B00" },
  iconWrap: {
    width: 84,
    height: 84,
    borderRadius: 42,
    backgroundColor: colors.accentSoft,
    alignItems: "center",
    justifyContent: "center",
  },
  med: { fontFamily: fonts.title, fontSize: sizes.h2, color: colors.text, textAlign: "center" },
  detail: { fontFamily: fonts.body, fontSize: sizes.body, color: colors.text },
  hint: { fontFamily: fonts.body, fontSize: sizes.bodyMin + 2, color: "#4A5A6A", textAlign: "center" },
  button: {
    flexDirection: "row",
    gap: 10,
    alignSelf: "stretch",
    minHeight: 72,
    borderRadius: 18,
    backgroundColor: colors.primary,
    alignItems: "center",
    justifyContent: "center",
  },
  buttonText: { fontFamily: fonts.bold, fontSize: sizes.button, color: "#fff" },
  list: { backgroundColor: colors.white, borderRadius: 20, padding: 18, gap: 14 },
  listTitle: { fontFamily: fonts.title, fontSize: sizes.h3 - 4, color: colors.text },
  row: { flexDirection: "row", alignItems: "center", gap: 12 },
  rowMed: { fontFamily: fonts.bold, fontSize: sizes.body, color: colors.text },
  rowSub: { fontFamily: fonts.body, fontSize: sizes.bodyMin, color: "#4A5A6A" },
});