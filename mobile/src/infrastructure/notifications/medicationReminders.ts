import { Platform } from "react-native";
import * as Notifications from "expo-notifications";
import type { PrescriptionItem } from "../../features/pillbox/application/prescriptions";

const CHANNEL_ID = "medication-reminders-v2";
const isReminder = (notification: Notifications.NotificationRequest) =>
  notification.content.data?.dosiaMedicationReminder === true;
const localDateString = (date: Date) =>
  `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;

export class MedicationReminders {
  private lastSchedule: string | null = null;
  private channelReady = false;
  private channelSetup: Promise<void> | null = null;

  async sync(items: PrescriptionItem[], requestPermission = false): Promise<boolean> {
    if (Platform.OS === "android") await this.ensureAndroidChannel();

    const today = localDateString(new Date());
    const signature = JSON.stringify({ today, items: items.map((item) => ({
      id: item.id,
      medication_name: item.medication_name,
      quantity: item.quantity,
      unit: item.unit,
      times: item.times,
      start: item.start,
      end: item.end,
    })) });

    if (items.length === 0) {
      await this.cancelExisting();
      this.lastSchedule = signature;
      return true;
    }

    let permission = await Notifications.getPermissionsAsync();
    if (permission.status !== "granted" && requestPermission) {
      permission = await Notifications.requestPermissionsAsync({
        ios: { allowAlert: true, allowSound: true },
      });
    }
    if (permission.status !== "granted") {
      await this.cancelExisting();
      this.lastSchedule = null;
      return false;
    }

    if (signature === this.lastSchedule) return true;

    await this.cancelExisting();
    for (const item of items) {
      if (item.end && item.end < today) continue;
      for (const time of item.times) {
        const [hour, minute] = time.split(":").map(Number);
        if (!Number.isInteger(hour) || hour < 0 || hour > 23
          || !Number.isInteger(minute) || minute < 0 || minute > 59) {
          throw new Error(`Horario inválido para ${item.medication_name}: ${time}`);
        }
        const startsLater = item.start > today;
        const trigger = startsLater
          ? {
            type: Notifications.SchedulableTriggerInputTypes.DATE as const,
            date: new Date(`${item.start}T${time}:00`),
            ...(Platform.OS === "android" ? { channelId: CHANNEL_ID } : {}),
          }
          : {
            type: Notifications.SchedulableTriggerInputTypes.DAILY as const,
            hour,
            minute,
            ...(Platform.OS === "android" ? { channelId: CHANNEL_ID } : {}),
          };
        await Notifications.scheduleNotificationAsync({
          content: {
            title: "Hora de tu medicamento",
            body: `Es momento de tomar ${item.medication_name} (${item.quantity} ${item.unit}).`,
            sound: "default",
            data: { dosiaMedicationReminder: true, prescriptionId: item.id },
          },
          trigger,
        });
      }
    }
    this.lastSchedule = signature;
    return true;
  }

  async retry(items: PrescriptionItem[]): Promise<boolean> {
    this.channelSetup = null;
    this.channelReady = false;
    this.lastSchedule = null;
    return this.sync(items, true);
  }

  private async ensureAndroidChannel(): Promise<void> {
    if (this.channelReady) return;
    if (!this.channelSetup) {
      this.channelSetup = Notifications.setNotificationChannelAsync(CHANNEL_ID, {
        name: "Recordatorios de medicamentos",
        importance: Notifications.AndroidImportance.MAX,
        vibrationPattern: [0, 250, 250, 250],
        sound: "default",
      }).then(() => {
        this.channelReady = true;
      }).catch((error: unknown) => {
        console.warn("Android rechazó la configuración del canal de recordatorios.", error);
        throw new Error(
          "Android no pudo configurar el canal de recordatorios. Usa una build de desarrollo de DOSIA y vuelve a intentar.",
        );
      });
    }
    await this.channelSetup;
  }

  private async cancelExisting(): Promise<void> {
    const scheduled = await Notifications.getAllScheduledNotificationsAsync();
    await Promise.all(
      scheduled.filter(isReminder).map((notification) =>
        Notifications.cancelScheduledNotificationAsync(notification.identifier)),
    );
  }
}
