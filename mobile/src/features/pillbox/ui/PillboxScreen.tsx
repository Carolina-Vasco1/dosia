import { useCallback, useEffect, useState } from "react";
import { Alert, KeyboardAvoidingView, Modal, Platform, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from "react-native";
import { Ionicons } from "@expo/vector-icons";
import DateTimePicker from "@react-native-community/datetimepicker";
import { useApp } from "../../../composition/AppContext";
import { colors, fonts, sizes } from "../../../shared/theme";
import { Screen } from "../../../shared/ui/Screen";
import type { PillboxView } from "../application/getPillboxStatus";
import { InvalidPrescriptionError, type PrescriptionItem } from "../application/prescriptions";
import { OfflineBanner } from "./OfflineBanner";

const localDateString = (date: Date) =>
  `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;

const dateFromString = (value: string) => {
  const [year, month, day] = value.split("-").map(Number);
  return new Date(year, month - 1, day);
};

const formatDate = (value: string) =>
  dateFromString(value).toLocaleDateString("es-EC", { day: "numeric", month: "long", year: "numeric" });

export function PillboxScreen() {
  const { getPillboxStatus, managePrescriptions, net, scheduler, apiUrl, reminders, profile } = useApp();
  const [view, setView] = useState<PillboxView | null>(null);
  const [items, setItems] = useState<PrescriptionItem[] | null>(null);
  const [open, setOpen] = useState(false);
  const [editing, setEditing] = useState<PrescriptionItem | null>(null);
  const [name, setName] = useState("");
  const [times, setTimes] = useState("");
  const [startDate, setStartDate] = useState(() => localDateString(new Date()));
  const [datePickerOpen, setDatePickerOpen] = useState(false);
  const [qty, setQty] = useState("1");
  const [formError, setFormError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [diag, setDiag] = useState<string | null>(null);
  const [patientName, setPatientName] = useState("Rosa");
  const [profileOpen, setProfileOpen] = useState(false);
  const [profileDraft, setProfileDraft] = useState("");
  const [profileError, setProfileError] = useState<string | null>(null);
  const [reminderMessage, setReminderMessage] = useState<string | null>(null);

  const load = useCallback(async (requestReminderPermission = false) => {
    const nextView = await getPillboxStatus.execute();
    setView(nextView);
    try {
      const list = await managePrescriptions.list();
      setItems(list);
      // Si el listado desde el servidor respondió bien, el servidor está activo
      setDiag(null);
      if (list.length) {
        try {
          const enabled = await reminders.sync(list, requestReminderPermission);
          setReminderMessage(enabled ? null : "Activa las notificaciones para recibir recordatorios con sonido.");
        } catch (e) {
          const msg = e instanceof Error ? e.message : String(e);
          setReminderMessage(`No se pudieron programar los recordatorios: ${msg}`);
        }
      } else {
        await reminders.sync([]);
        setReminderMessage(null);
      }
    } catch (e) {
      const msg = e instanceof Error ? e.message : String(e);
      setDiag(scheduler.lastError ?? msg);
    }
  }, [getPillboxStatus, managePrescriptions, reminders, scheduler]);

  useEffect(() => {
    void profile.getName().then(setPatientName).catch((e: unknown) => {
      setDiag(e instanceof Error ? e.message : String(e));
    });
    void load(true);
    const off1 = net.subscribe(() => void load());
    const off2 = scheduler.onSynced(() => void load());
    const t = setInterval(() => void load(), 15_000);
    return () => {
      off1();
      off2();
      clearInterval(t);
    };
  }, [load, net, profile, scheduler]);

  const save = async () => {
    setFormError(null);
    setSaving(true);
    let saved = false;
    const previousIds = new Set((items ?? []).map((item) => item.id));
    let operationError: unknown;
    try {
      const input = {
        name,
        times: times.split(",").map((value) => value.trim()),
        quantity: Number(qty.replace(",", ".")),
        unit: editing?.unit,
        start: startDate,
        end: editing?.end,
      };
      if (editing) await managePrescriptions.update(editing.id, input);
      else await managePrescriptions.add(input);
    } catch (e) {
      if (e instanceof InvalidPrescriptionError) {
        setFormError(e.message);
        setSaving(false);
        return;
      }
      operationError = e;
    }

    try {
      const latest = await managePrescriptions.list();
      setItems(latest);
      const expectedTimes = times.split(",").map((value) => {
        const [hour, minute] = value.trim().split(":");
        return `${String(Number(hour)).padStart(2, "0")}:${minute ?? "00"}`;
      }).sort();
      const matchesInput = (item: PrescriptionItem) =>
        item.medication_name.trim().toLocaleLowerCase() === name.trim().toLocaleLowerCase()
        && Number(item.quantity) === Number(qty.replace(",", "."))
        && item.unit === (editing?.unit ?? "pastilla")
        && item.start === startDate
        && JSON.stringify([...item.times].sort()) === JSON.stringify(expectedTimes);
      saved = editing
        ? latest.some((item) => item.id === editing.id && matchesInput(item))
        : latest.some((item) => !previousIds.has(item.id) && matchesInput(item));

      if (!saved) {
        const detail = operationError instanceof Error ? ` (${operationError.message})` : "";
        setFormError(`El servidor no confirmó el cambio${detail}.`);
      }
    } catch (verifyError) {
      const operationMessage = operationError instanceof Error ? ` ${operationError.message}.` : "";
      const verificationMessage = verifyError instanceof Error ? verifyError.message : String(verifyError);
      setFormError(`No pude confirmar el guardado.${operationMessage} ${verificationMessage}`);
    } finally {
      setSaving(false);
    }
    if (!saved) return;

    setOpen(false);
    setEditing(null);
    setName("");
    setTimes("");
    setStartDate(localDateString(new Date()));
    setDatePickerOpen(false);
    setQty("1");
    const synchronized = await scheduler.syncNow();
    try {
      await load(true);
      if (!synchronized) {
        setDiag(`La pastilla se guardó, pero las tomas no se sincronizaron aún: ${scheduler.lastError ?? "error de sincronización"}`);
      }
    } catch (e) {
      const message = e instanceof Error ? e.message : String(e);
      setDiag(`La pastilla se guardó, pero no se pudo actualizar la pantalla: ${message}`);
    }
  };

  const edit = (it: PrescriptionItem) => {
    setEditing(it);
    setName(it.medication_name);
    setTimes(it.times.join(", "));
    setStartDate(it.start);
    setDatePickerOpen(false);
    setQty(it.quantity);
    setFormError(null);
    setOpen(true);
  };

  const savePatientName = async () => {
    const next = profileDraft.trim();
    if (!next) {
      setProfileError("Escribe el nombre del paciente.");
      return;
    }
    try {
      await profile.saveName(next);
      setPatientName(next);
      setProfileOpen(false);
      setProfileError(null);
    } catch (e) {
      setProfileError(e instanceof Error ? e.message : String(e));
    }
  };

  const retryReminders = async () => {
    if (!items) return;
    setReminderMessage("Reintentando configuración de recordatorios…");
    try {
      const enabled = await reminders.retry(items);
      setReminderMessage(enabled ? null : "Activa las notificaciones para recibir recordatorios con sonido.");
    } catch (e) {
      const message = e instanceof Error ? e.message : String(e);
      setReminderMessage(`No se pudieron programar los recordatorios: ${message}`);
    }
  };

  const remove = (it: PrescriptionItem) =>
    Alert.alert("Quitar pastilla", `¿Quitar ${it.medication_name}?`, [
      { text: "No", style: "cancel" },
      {
        text: "Sí, quitar",
        style: "destructive",
        onPress: async () => {
          let removed = false;
          let operationError: unknown;
          try {
            await managePrescriptions.remove(it.id);
          } catch (e) {
            operationError = e;
          }

          try {
            const latest = await managePrescriptions.list();
            setItems(latest);
            removed = !latest.some((item) => item.id === it.id);
          } catch (verificationError) {
            const operationMessage = operationError instanceof Error
              ? ` Error al quitar: ${operationError.message}.`
              : "";
            const verificationMessage = verificationError instanceof Error
              ? verificationError.message
              : String(verificationError);
            Alert.alert(
              "No se pudo confirmar",
              `${operationMessage}No pude verificar el resultado: ${verificationMessage}`,
            );
            return;
          }

          if (!removed) {
            const message = operationError instanceof Error
              ? ` ${operationError.message}`
              : "";
            Alert.alert("No se pudo quitar", `El servidor todavía muestra esta pastilla.${message}`);
            return;
          }

          const synchronized = await scheduler.syncNow();
          try {
            await load();
            if (!synchronized) {
              setDiag(`La pastilla se quitó, pero las tomas no se sincronizaron aún: ${scheduler.lastError ?? "error de sincronización"}`);
            }
          } catch (e) {
            const message = e instanceof Error ? e.message : String(e);
            setDiag(`La pastilla se quitó, pero no se pudo actualizar la pantalla: ${message}`);
          }
        },
      },
    ]);

  if (!view) return <Screen />;
  return (
    <Screen>
      <ScrollView contentContainerStyle={s.content}>
        <View style={s.titleRow}>
          <Text style={s.title} accessibilityRole="header">Mi pastillero</Text>
          <Pressable
            onPress={() => { setProfileDraft(patientName); setProfileError(null); setProfileOpen(true); }}
            accessibilityRole="button"
            accessibilityLabel={`Cambiar nombre de paciente, actual ${patientName}`}
            style={s.profileButton}
          >
            <Ionicons name="person-circle-outline" size={25} color={colors.primary} />
            <Text style={s.profileText}>{patientName}</Text>
            <Ionicons name="create-outline" size={20} color={colors.primary} />
          </Pressable>
        </View>
        <View style={s.card}>
          <View style={[s.check, view.jammed && s.checkAlert]}>
            <Ionicons name={view.jammed ? "warning" : "checkmark"} size={48} color={view.jammed ? colors.alert : colors.primary} />
          </View>
          <Text style={s.big}>{view.message}</Text>
          {view.autonomyDays !== null && <Text style={s.text}>Tu pastillero tiene batería para {view.autonomyDays} días.</Text>}
          <Text style={s.text}>
            Hoy te {view.pendingToday === 1 ? "queda " : "quedan "}
            <Text style={s.bold}>{view.pendingToday} {view.pendingToday === 1 ? "toma" : "tomas"}</Text>.
          </Text>
        </View>
        {view.offline && <OfflineBanner unsynced={view.unsyncedRecords} />}
        {reminderMessage && (
          <Pressable onPress={() => void retryReminders()} accessibilityRole="button">
            <Text style={s.reminder}>{reminderMessage} Toca para reintentar.</Text>
          </Pressable>
        )}
        {diag && (
          <Text style={s.diag}>
            No se pudo conectar con el servidor ({apiUrl}): {diag}. Revisa que el celular y la PC estén en el mismo Wi-Fi.
          </Text>
        )}

        <View style={s.listCard}>
          <Text style={s.listTitle}>Mis pastillas</Text>
          {items && items.length === 0 && <Text style={s.hint}>Aún no has agregado ninguna.</Text>}
          {items === null && <Text style={s.hint}>No se pudo cargar la lista (sin conexión).</Text>}
          {items?.map((it) => (
            <View key={it.id} style={s.itemRow}>
              <View style={{ flex: 1 }}>
                <Text style={s.itemName}>{it.medication_name}</Text>
                <Text style={s.hint}>{it.quantity} {it.unit} · {it.times.join(", ")}</Text>
                <Text style={s.hint}>Desde {formatDate(it.start)}</Text>
              </View>
              <Pressable onPress={() => edit(it)} accessibilityRole="button" accessibilityLabel={`Editar ${it.medication_name}`} style={s.trash}>
                <Ionicons name="create-outline" size={25} color={colors.primary} />
              </Pressable>
              <Pressable onPress={() => remove(it)} accessibilityRole="button" accessibilityLabel={`Quitar ${it.medication_name}`} style={s.trash}>
                <Ionicons name="trash-outline" size={26} color={colors.alert} />
              </Pressable>
            </View>
          ))}
          <Pressable onPress={() => {
            setEditing(null);
            setName("");
            setTimes("");
            setStartDate(localDateString(new Date()));
            setDatePickerOpen(false);
            setQty("1");
            setFormError(null);
            setOpen(true);
          }} accessibilityRole="button" style={s.addBtn}>
            <Ionicons name="add" size={30} color="#fff" />
            <Text style={s.addText}>Agregar pastilla</Text>
          </Pressable>
        </View>
      </ScrollView>

      <Modal visible={open} animationType="slide" transparent onRequestClose={() => setOpen(false)}>
        <KeyboardAvoidingView behavior={Platform.OS === "ios" ? "padding" : undefined} style={s.backdrop}>
          <View style={s.sheet}>
            <ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={s.sheetContent}>
              <Text style={s.listTitle}>{editing ? "Editar pastilla" : "Nueva pastilla"}</Text>
              <Text style={s.label}>Nombre</Text>
              <TextInput style={s.input} value={name} onChangeText={setName} placeholder="Ej. Losartán" autoCapitalize="sentences" />
              <Text style={s.label}>Horarios (24 h, separados por coma)</Text>
              <TextInput style={s.input} value={times} onChangeText={setTimes} placeholder="Ej. 14 o 14:00, 20:00" keyboardType="numbers-and-punctuation" />
              <Text style={s.label}>Fecha de inicio (se repetirá cada día)</Text>
              <Pressable
                onPress={() => setDatePickerOpen(true)}
                accessibilityRole="button"
                accessibilityLabel={`Elegir fecha de inicio, ${formatDate(startDate)}`}
                style={s.dateButton}
              >
                <Ionicons name="calendar-outline" size={22} color={colors.primary} />
                <Text style={s.dateText}>{formatDate(startDate)}</Text>
                <Text style={s.dateAction}>Cambiar</Text>
              </Pressable>
              {datePickerOpen && (
                <View>
                  <DateTimePicker
                    value={dateFromString(startDate)}
                    mode="date"
                    display={Platform.OS === "ios" ? "spinner" : "default"}
                    onChange={(_event, selectedDate) => {
                      if (selectedDate) setStartDate(localDateString(selectedDate));
                      if (Platform.OS === "android") setDatePickerOpen(false);
                    }}
                  />
                  {Platform.OS === "ios" && (
                    <Pressable onPress={() => setDatePickerOpen(false)} accessibilityRole="button" style={s.dateDone}>
                      <Text style={s.dateAction}>Listo</Text>
                    </Pressable>
                  )}
                </View>
              )}
              <Text style={s.label}>Cantidad (pastillas)</Text>
              <TextInput style={s.input} value={qty} onChangeText={setQty} keyboardType="decimal-pad" />
              {formError && <Text style={s.error}>{formError}</Text>}
              <Pressable onPress={save} disabled={saving} accessibilityRole="button" style={[s.addBtn, saving && { opacity: 0.5 }]}>
                <Text style={s.addText}>{saving ? "Guardando…" : "Guardar"}</Text>
              </Pressable>
              <Pressable onPress={() => { setOpen(false); setDatePickerOpen(false); }} accessibilityRole="button" style={s.cancel}>
                <Text style={s.cancelText}>Cancelar</Text>
              </Pressable>
            </ScrollView>
          </View>
        </KeyboardAvoidingView>
      </Modal>

      <Modal visible={profileOpen} animationType="slide" transparent onRequestClose={() => setProfileOpen(false)}>
        <KeyboardAvoidingView behavior={Platform.OS === "ios" ? "padding" : undefined} style={s.backdrop}>
          <View style={s.sheet}>
            <Text style={s.listTitle}>Nombre del paciente</Text>
            <TextInput
              style={s.input}
              value={profileDraft}
              onChangeText={setProfileDraft}
              placeholder="Ej. Rosa"
              autoCapitalize="words"
              maxLength={80}
            />
            {profileError && <Text style={s.error}>{profileError}</Text>}
            <Pressable onPress={() => void savePatientName()} accessibilityRole="button" style={s.addBtn}>
              <Text style={s.addText}>Guardar nombre</Text>
            </Pressable>
            <Pressable onPress={() => setProfileOpen(false)} accessibilityRole="button" style={s.cancel}>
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
  titleRow: { gap: 8 },
  title: { fontFamily: fonts.title, fontSize: sizes.h1, color: colors.text },
  profileButton: { alignSelf: "flex-start", flexDirection: "row", alignItems: "center", gap: 6, paddingVertical: 4 },
  profileText: { fontFamily: fonts.bold, fontSize: sizes.body, color: colors.text },
  card: { backgroundColor: colors.white, borderRadius: 24, padding: 24, alignItems: "center", gap: 12 },
  check: { width: 88, height: 88, borderRadius: 44, backgroundColor: colors.primarySoft, alignItems: "center", justifyContent: "center" },
  checkAlert: { backgroundColor: colors.alertSoft },
  big: { fontFamily: fonts.title, fontSize: sizes.h3, color: colors.text },
  text: { fontFamily: fonts.body, fontSize: sizes.body, color: colors.text, textAlign: "center" },
  bold: { fontFamily: fonts.bold },
  reminder: { fontFamily: fonts.body, fontSize: sizes.bodyMin, color: "#6B4200", backgroundColor: colors.accentSoft, borderRadius: 14, padding: 12 },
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
  sheet: { backgroundColor: colors.background, borderTopLeftRadius: 28, borderTopRightRadius: 28, paddingHorizontal: 22, paddingTop: 22, maxHeight: "92%" },
  sheetContent: { gap: 8, paddingBottom: 34 },
  label: { fontFamily: fonts.bold, fontSize: sizes.bodyMin + 2, color: colors.text, marginTop: 6 },
  input: { backgroundColor: colors.white, borderRadius: 14, borderWidth: 2, borderColor: "#E3E9E8", paddingHorizontal: 16, paddingVertical: 12, fontFamily: fonts.body, fontSize: sizes.body, color: colors.text },
  dateButton: { minHeight: 52, flexDirection: "row", alignItems: "center", gap: 10, paddingHorizontal: 14, borderRadius: 14, borderWidth: 2, borderColor: "#E3E9E8", backgroundColor: colors.white },
  dateText: { flex: 1, fontFamily: fonts.body, fontSize: sizes.body, color: colors.text },
  dateAction: { fontFamily: fonts.bold, fontSize: sizes.bodyMin + 1, color: colors.primary },
  dateDone: { alignItems: "flex-end", padding: 10 },
  error: { fontFamily: fonts.body, fontSize: sizes.bodyMin, color: colors.alert },
  cancel: { alignItems: "center", paddingVertical: 14 },
  cancelText: { fontFamily: fonts.bold, fontSize: sizes.body, color: "#4A5A6A" },
});