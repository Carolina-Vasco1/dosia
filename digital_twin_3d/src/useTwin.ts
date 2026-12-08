import { useCallback, useEffect, useRef, useState } from "react";

export interface ScheduledDose {
  occurrence_id: string;
  scheduled_at: string;
  medication_name: string;
  dose_label: string;
}

export interface TwinEvent {
  type: "DOSE_DISPENSED" | "DOSE_TAKEN" | "JAM_DETECTED" | "TELEMETRY_HEARTBEAT";
  event_id: string;
  seq: number;
  device_ts: string;
  occurrence_id?: string;
  battery_percent?: number;
  autonomy_hours?: number;
  jammed?: boolean;
}

export interface ConsoleEntry {
  at: string;
  direction: "RX" | "TX" | "LOCAL";
  message: string;
}

interface PersistentState {
  batteryPercent: number;
  jammed: boolean;
  demoOffline: boolean;
  rtcDriftSeconds: number;
  schedule: ScheduledDose[];
  dispensedIds: string[];
  takenIds: string[];
  outbox: TwinEvent[];
  sequence: number;
  console: ConsoleEntry[];
}

const EMPTY_STATE: PersistentState = {
  batteryPercent: 100,
  jammed: false,
  demoOffline: false,
  rtcDriftSeconds: 0,
  schedule: [],
  dispensedIds: [],
  takenIds: [],
  outbox: [],
  sequence: 0,
  console: [],
};

const socketBase = import.meta.env.VITE_API_WS ?? "ws://localhost:8000";
const storageKey = (deviceId: string) => `dosia.digitalTwin.v1.${deviceId}`;

function isScheduledDose(value: unknown): value is ScheduledDose {
  if (!value || typeof value !== "object") return false;
  const item = value as Record<string, unknown>;
  return typeof item.occurrence_id === "string"
    && typeof item.scheduled_at === "string"
    && typeof item.medication_name === "string"
    && typeof item.dose_label === "string";
}

function loadState(deviceId: string): PersistentState {
  try {
    const raw = localStorage.getItem(storageKey(deviceId));
    if (!raw) return EMPTY_STATE;
    const stored = JSON.parse(raw) as Partial<PersistentState>;
    return {
      ...EMPTY_STATE,
      ...stored,
      schedule: Array.isArray(stored.schedule) ? stored.schedule.filter(isScheduledDose) : [],
      dispensedIds: Array.isArray(stored.dispensedIds) ? stored.dispensedIds : [],
      takenIds: Array.isArray(stored.takenIds) ? stored.takenIds : [],
      outbox: Array.isArray(stored.outbox) ? stored.outbox : [],
      console: Array.isArray(stored.console) ? stored.console.slice(-10) : [],
    };
  } catch (error) {
    console.error("No se pudo recuperar el estado local del gemelo digital.", error);
    return EMPTY_STATE;
  }
}

function eventId(): string {
  return typeof crypto.randomUUID === "function"
    ? crypto.randomUUID()
    : `${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

export function useTwin(deviceId: string) {
  const [state, setState] = useState<PersistentState>(() => loadState(deviceId));
  const [connected, setConnected] = useState(false);
  const [connectionError, setConnectionError] = useState<string | null>(null);
  const [dispensingOccurrenceId, setDispensingOccurrenceId] = useState<string | null>(null);
  const stateRef = useRef(state);
  const socketRef = useRef<WebSocket | null>(null);

  const commit = useCallback((update: (current: PersistentState) => PersistentState) => {
    const next = update(stateRef.current);
    stateRef.current = next;
    setState(next);
    try {
      localStorage.setItem(storageKey(deviceId), JSON.stringify(next));
    } catch (error) {
      console.error("No se pudo guardar el estado local del gemelo digital.", error);
    }
  }, [deviceId]);

  const log = useCallback((direction: ConsoleEntry["direction"], message: unknown) => {
    commit((current) => ({
      ...current,
      console: [
        ...current.console,
        { at: new Date().toLocaleTimeString(), direction, message: JSON.stringify(message) },
      ].slice(-10),
    }));
  }, [commit]);

  const sendEvent = useCallback((
    type: TwinEvent["type"],
    fields: Partial<Omit<TwinEvent, "type" | "event_id" | "seq" | "device_ts">> = {},
  ) => {
    let outgoing: TwinEvent | null = null;
    commit((current) => {
      outgoing = {
        type,
        event_id: eventId(),
        seq: current.sequence + 1,
        device_ts: new Date(Date.now() + current.rtcDriftSeconds * 1000).toISOString(),
        ...fields,
      };
      return {
        ...current,
        sequence: outgoing.seq,
        outbox: [...current.outbox, outgoing].slice(-500),
        console: [
          ...current.console,
          { at: new Date().toLocaleTimeString(), direction: "TX" as const, message: JSON.stringify(outgoing) },
        ].slice(-10),
      };
    });
    const socket = socketRef.current;
    if (outgoing && socket?.readyState === WebSocket.OPEN) {
      socket.send(JSON.stringify(outgoing));
    }
  }, [commit]);

  const handleServerMessage = useCallback((raw: string) => {
    let message: unknown;
    try {
      message = JSON.parse(raw);
    } catch (error) {
      setConnectionError(error instanceof Error ? error.message : String(error));
      return;
    }
    if (!message || typeof message !== "object") return;
    const data = message as Record<string, unknown>;
    log("RX", data);

    if (data.type === "PING") {
      const acknowledged = typeof data.last_received_seq === "number" ? data.last_received_seq : 0;
      commit((current) => ({
        ...current,
        sequence: Math.max(current.sequence, acknowledged),
        outbox: current.outbox.filter((item) => item.seq > acknowledged),
      }));
      return;
    }
    if (data.type === "DISPENSE_DOSE" && data.action === "SCHEDULE" && Array.isArray(data.items)) {
      const items = data.items.filter(isScheduledDose);
      commit((current) => ({ ...current, schedule: items }));
    }
  }, [commit, log]);

  useEffect(() => {
    let stopped = false;
    let retryTimer: number | undefined;
    let retryDelay = 1000;

    const connect = () => {
      if (stopped || stateRef.current.demoOffline) return;
      const socket = new WebSocket(`${socketBase}/ws/dispenser/${encodeURIComponent(deviceId)}`);
      socketRef.current = socket;
      socket.onopen = () => {
        retryDelay = 1000;
        setConnected(true);
        setConnectionError(null);
        for (const item of stateRef.current.outbox) socket.send(JSON.stringify(item));
        sendEvent("TELEMETRY_HEARTBEAT", {
          battery_percent: stateRef.current.batteryPercent,
          autonomy_hours: Math.round(stateRef.current.batteryPercent * 0.96 * 10) / 10,
          jammed: stateRef.current.jammed,
        });
      };
      socket.onmessage = (event) => handleServerMessage(String(event.data));
      socket.onerror = () => setConnectionError("No se pudo conectar al WebSocket del backend.");
      socket.onclose = (event) => {
        setConnected(false);
        socketRef.current = null;
        if (event.code === 4404) {
          setConnectionError("Registra este dispositivo en el backend antes de conectarlo.");
        } else if (!stopped && !stateRef.current.demoOffline) {
          setConnectionError(`WebSocket desconectado (${event.code}). Reintentando…`);
          retryTimer = window.setTimeout(connect, retryDelay);
          retryDelay = Math.min(retryDelay * 2, 15000);
        }
      };
    };

    if (!state.demoOffline) connect();
    else {
      setConnected(false);
      setConnectionError("Modo Demo Offline: se guardan eventos y horarios localmente.");
    }

    return () => {
      stopped = true;
      if (retryTimer !== undefined) window.clearTimeout(retryTimer);
      socketRef.current?.close();
      socketRef.current = null;
    };
  }, [deviceId, handleServerMessage, sendEvent, state.demoOffline]);

  useEffect(() => {
    if (!connected) return;
    const timer = window.setInterval(() => {
      const current = stateRef.current;
      sendEvent("TELEMETRY_HEARTBEAT", {
        battery_percent: current.batteryPercent,
        autonomy_hours: Math.round(current.batteryPercent * 0.96 * 10) / 10,
        jammed: current.jammed,
      });
    }, 30000);
    return () => window.clearInterval(timer);
  }, [connected, sendEvent]);

  const dispense = useCallback((dose: ScheduledDose) => {
    if (stateRef.current.dispensedIds.includes(dose.occurrence_id)) return;
    commit((latest) => ({
      ...latest,
      dispensedIds: [...latest.dispensedIds, dose.occurrence_id],
    }));
    setDispensingOccurrenceId(dose.occurrence_id);
    sendEvent("DOSE_DISPENSED", { occurrence_id: dose.occurrence_id });
    window.setTimeout(() => {
      setDispensingOccurrenceId((active) => active === dose.occurrence_id ? null : active);
    }, 2500);
  }, [commit, sendEvent]);

  useEffect(() => {
    const timer = window.setInterval(() => {
      const current = stateRef.current;
      if (current.jammed || current.batteryPercent === 0) return;
      const now = Date.now() + current.rtcDriftSeconds * 1000;
      const dose = current.schedule.find((item) => {
        const dueAt = Date.parse(item.scheduled_at);
        return dueAt <= now
          && now - dueAt <= 15 * 60 * 1000
          && !current.dispensedIds.includes(item.occurrence_id);
      });
      if (!dose) return;
      dispense(dose);
    }, 1000);
    return () => window.clearInterval(timer);
  }, [dispense]);

  const simulateDispense = useCallback(() => {
    const current = stateRef.current;
    if (current.jammed || current.batteryPercent === 0) return;
    const dose = current.schedule.find((item) =>
      !current.dispensedIds.includes(item.occurrence_id)
      && !current.takenIds.includes(item.occurrence_id));
    if (dose) dispense(dose);
  }, [dispense]);

  const simulateTake = useCallback(() => {
    const current = stateRef.current;
    const occurrenceId = [...current.dispensedIds].reverse()
      .find((id) => !current.takenIds.includes(id));
    if (!occurrenceId) return;
    commit((latest) => ({
      ...latest,
      takenIds: [...latest.takenIds, occurrenceId],
    }));
    sendEvent("DOSE_TAKEN", { occurrence_id: occurrenceId });
  }, [commit, sendEvent]);

  const simulateJam = useCallback(() => {
    commit((current) => ({ ...current, jammed: true }));
    sendEvent("JAM_DETECTED");
  }, [commit, sendEvent]);

  const clearJam = useCallback(() => {
    commit((current) => ({ ...current, jammed: false }));
    const current = stateRef.current;
    sendEvent("TELEMETRY_HEARTBEAT", {
      battery_percent: current.batteryPercent,
      autonomy_hours: Math.round(current.batteryPercent * 0.96 * 10) / 10,
      jammed: false,
    });
  }, [commit, sendEvent]);

  const drainBattery = useCallback(() => {
    commit((current) => ({ ...current, batteryPercent: Math.max(0, current.batteryPercent - 20) }));
    const current = stateRef.current;
    sendEvent("TELEMETRY_HEARTBEAT", {
      battery_percent: current.batteryPercent,
      autonomy_hours: Math.round(current.batteryPercent * 0.96 * 10) / 10,
      jammed: current.jammed,
    });
  }, [commit, sendEvent]);

  const resetBattery = useCallback(() => {
    commit((current) => ({ ...current, batteryPercent: 100 }));
    const current = stateRef.current;
    sendEvent("TELEMETRY_HEARTBEAT", {
      battery_percent: current.batteryPercent,
      autonomy_hours: 96,
      jammed: current.jammed,
    });
  }, [commit, sendEvent]);

  const setDemoOffline = useCallback((demoOffline: boolean) => {
    commit((current) => ({ ...current, demoOffline }));
  }, [commit]);

  const setRtcDrift = useCallback((rtcDriftSeconds: number) => {
    commit((current) => ({ ...current, rtcDriftSeconds }));
  }, [commit]);

  return {
    state,
    connected,
    connectionError,
    dispensingOccurrenceId,
    simulateDispense,
    simulateTake,
    simulateJam,
    clearJam,
    drainBattery,
    resetBattery,
    setDemoOffline,
    setRtcDrift,
  };
}
