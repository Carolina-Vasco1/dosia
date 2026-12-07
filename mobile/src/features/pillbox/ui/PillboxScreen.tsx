import { useCallback, useEffect, useState } from "react";
import { Alert, KeyboardAvoidingView, Modal, Platform, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from "react-native";
import { Ionicons } from "@expo/vector-icons";
import { useApp } from "../../../composition/AppContext";
import { colors, fonts, sizes } from "../../../shared/theme";
import { Screen } from "../../../shared/ui/Screen";
import type { PillboxView } from "../application/getPillboxStatus";
import { InvalidPrescriptionError, type PrescriptionItem } from "../application/prescriptions";
import { OfflineBanner } from "./OfflineBanner";

export function PillboxScreen() {
  const { getPillboxStatus, managePrescriptions, net, scheduler, apiUrl } = useApp();
  const [view, setView] = useState<PillboxView | null>(null);
  const [items, setItems] = useState<PrescriptionItem[] | null>(null);
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const [time, setTime] = useState("");
  const [qty, setQty] = useState("1");
  const [formError, setFormError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [diag, setDiag] = useState<string | null>(null);

  const load = useCallback(async () => {
    setView(await getPillboxStatus.execute());
    setDiag(scheduler.lastError);
    try { setItems(await managePrescriptions.list()); } catch { /* sin servidor: se conserva la última lista */ }
  }, [getPillboxStatus, managePrescriptions, scheduler]);

  useEffect(() => {
    void load();
    const off1 = net.subscribe(() => void load());
    const off2 = scheduler.onSynced(() => void load());
    const t = setInterval(() => void load(), 30_000);
    return () => { off1(); off2(); clearInterval(t); };
  }, [load, net, scheduler]);

  const save = async () => {
    setFormError(null); setSaving(true);
    try {
      await managePrescriptions.add({ name, time, quantity: Number(qty.replace(",", ".")) });
      setOpen(false); setName(""); setTime(""); setQty("1");
      scheduler.kick(); await load();
    } catch (e) {
      setFormError(e instanceof InvalidPrescriptionError ? e.message : "No pude guardar. Revisa que el servidor esté encendido.");
    } finally { setSaving(false); }
  };

  const remove = (it: PrescriptionItem) =>
    Alert.alert("Quitar pastilla", `¿Quitar ${it.medication_name}?`, [
      { text: "No", style: "cancel" },
      { text: "Sí, quitar", style: "destructive", onPress: async () => { try { await managePrescriptions.remove(it.id); scheduler.kick(); await load(); } catch { Alert.alert("Sin conexión", "Necesitas conexión con el servidor para quitar pastillas."); } } },
    ]);

  if (!view) return <Screen />;
  return (
    <Screen>
      <ScrollView contentContainerStyle={s.content}>
        <Text style={s.title} accessibilityRole="header">Mi pastillero</Text>
        <View style={s.card}>
          <View style={s.check}><Ionicons name="checkmark" size={48} color={colors.primary} /></View>
          <Text style={s.big}>{view.message}</Text>
          {view.autonomyDays !== null && <Text style={s.text}>Tu pastillero tiene batería para {view.autonomyDays} días.</Text>}
          <Text style={s.text}>
            Hoy te {view.pendingToday === 1 ? "queda " : "quedan "}
            <Text style={s.bold}>{view.pendingToday} {view.pendingToday === 1 ? "toma" : "tomas"}</Text>.
          </Text>
        </View>
        {view.offline && <OfflineBanner unsynced={view.unsyncedRecords} />}
        {diag && <Text style={s.diag}>No se pudo conectar con el servidor ({apiUrl}). Revisa que el celular y la PC estén en el mismo Wi-Fi y que la IP del archivo .env sea correcta.</Text>}

        <View style={s.listCard}>
          <Text style={s.listTitle}>Mis pastillas</Text>
          {items && items.length === 0 && <Text style={s.hint}>Aún no has agregado ninguna.</Text>}
          {items === null && <Text style={s.hint}>No se pudo cargar la lista (sin conexión).</Text>}
          {items?.map((it) => (
            <View key={it.id} style={s.itemRow}>
              <View style={{ flex: 1 }}>
                <Text style={s.itemName}>{it.medication_name}</Text>
                <Text style={s.hint}>{it.quantity} {it.unit} · {it.times.join(", ")}</Text>
              </View>
              <Pressable onPress={() => remove(it)} accessibilityRole="button" accessibilityLabel={`Quitar ${it.medication_name}`} style={s.trash}>
                <Ionicons name="trash-outline" size={26} color={colors.alert} />
              </Pressable>
            </View>
          ))}
          <Pressable onPress={() => { setFormError(null); setOpen(true); }} accessibilityRole="button" style={s.addBtn}>
            <Ionicons name="add" size={30} color="#fff" />
            <Text style={s.addText}>Agregar pastilla</Text>
          </Pressable>
        </View>
      </ScrollView>

      <Modal visible={open} animationType="slide" transparent onRequestClose={() => setOpen(false)}>
        <KeyboardAvoidingView behavior={Platform.OS === "ios" ? "padding" : undefined} style={s.backdrop}>
          <View style={s.sheet}>
            <Text style={s.listTitle}>Nueva pastilla</Text>
            <Text style={s.label}>Nombre</Text>
            <TextInput style={s.input} value={name} onChangeText={setName} placeholder="Ej. Losartán" autoCapitalize="sentences" />
            <Text style={s.label}>Hora (24 h)</Text>
            <TextInput style={s.input} value={time} onChangeText={setTime} placeholder="Ej. 14:00" keyboardType="numbers-and-punctuation" maxLength={5} />
            <Text style={s.label}>Cantidad (pastillas)</Text>
            <TextInput style={s.input} value={qty} onChangeText={setQty} keyboardType="decimal-pad" />
            {formError && <Text style={s.error}>{formError}</Text>}
            <Pressable onPress={save} disabled={saving} accessibilityRole="button" style={[s.addBtn, saving && { opacity: 0.5 }]}>
              <Text style={s.addText}>{saving ? "Guardando…" : "Guardar"}</Text>
            </Pressable>
            <Pressable onPress={() => setOpen(false)} accessibilityRole="button" style={s.cancel}>
              <Text style={s.cancelText}>Cancelar</Text>
            </Pressable>
          </View>
        </KeyboardAvoidingView>
      </Modal>
    </Screen>
  );
}

const s = StyleSheet.create({
  content: { padding: 20, gap: 18, paddingBottom: 40 },
  title: { fontFamily: fonts.title, fontSize: sizes.h1, color: colors.text },
  card: { backgroundColor: colors.white, borderRadius: 24, padding: 24, alignItems: "center", gap: 12 },
  check: { width: 88, height: 88, borderRadius: 44, backgroundColor: colors.primarySoft, alignItems: "center", justifyContent: "center" },
  big: { fontFamily: fonts.title, fontSize: sizes.h3, color: colors.text },
  text: { fontFamily: fonts.body, fontSize: sizes.body, color: colors.text, textAlign: "center" },
  bold: { fontFamily: fonts.bold },
  diag: { fontFamily: fonts.body, fontSize: sizes.bodyMin, color: "#8E1B1B", backgroundColor: colors.alertSoft, borderRadius: 14, padding: 14 },
  listCard: { backgroundColor: colors.white, borderRadius: 20, padding: 18, gap: 12 },
  listTitle: { fontFamily: fonts.title, fontSize: sizes.h3 - 4, color: colors.text },
  hint: { fontFamily: fonts.body, fontSize: sizes.bodyMin, color: "#4A5A6A" },
  itemRow: { flexDirection: "row", alignItems: "center", gap: 10, borderTopWidth: 1, borderTopColor: "#E3E9E8", paddingTop: 10 },
  itemName: { fontFamily: fonts.bold, fontSize: sizes.body, color: colors.text },
  trash: { padding: 10 },
  addBtn: { flexDirection: "row", gap: 8, minHeight: 64, borderRadius: 18, backgroundColor: colors.primary, alignItems: "center", justifyContent: "center", marginTop: 6 },
  addText: { fontFamily: fonts.bold, fontSize: sizes.button - 2, color: "#fff" },
  backdrop: { flex: 1, justifyContent: "flex-end", backgroundColor: "rgba(22,38,58,0.45)" },
  sheet: { backgroundColor: colors.background, borderTopLeftRadius: 28, borderTopRightRadius: 28, padding: 22, gap: 8, paddingBottom: 34 },
  label: { fontFamily: fonts.bold, fontSize: sizes.bodyMin + 2, color: colors.text, marginTop: 6 },
  input: { backgroundColor: colors.white, borderRadius: 14, borderWidth: 2, borderColor: "#E3E9E8", paddingHorizontal: 16, paddingVertical: 12, fontFamily: fonts.body, fontSize: sizes.body, color: colors.text },
  error: { fontFamily: fonts.body, fontSize: sizes.bodyMin, color: colors.alert },
  cancel: { alignItems: "center", paddingVertical: 14 },
  cancelText: { fontFamily: fonts.bold, fontSize: sizes.body, color: "#4A5A6A" },
});
