import { useEffect, useState } from "react";
import { DispenserScene, type LedState } from "./DispenserScene";
import { useTwin } from "./useTwin";

const DEVICE_ID = import.meta.env.VITE_DISPENSER_ID ?? "disp-1";

function localTime(iso: string): string {
  const date = new Date(iso);
  return Number.isNaN(date.getTime())
    ? "Horario inválido"
    : date.toLocaleString([], { weekday: "short", hour: "2-digit", minute: "2-digit" });
}

export default function App() {
  const {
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
  } = useTwin(DEVICE_ID);
  const [now, setNow] = useState(Date.now());

  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, []);

  const ledState: LedState = state.demoOffline || !connected || state.batteryPercent === 0
    ? "disconnected"
    : state.jammed
      ? "jammed"
      : state.batteryPercent <= 20
        ? "low-battery"
        : dispensingOccurrenceId
          ? "dispensing"
          : "idle";
  const ledLabels: Record<LedState, string> = {
    idle: "En espera",
    dispensing: "Dispensando",
    jammed: "Atasco detectado",
    "low-battery": "Batería baja",
    disconnected: "Desconectado",
  };
  const rtc = new Date(now + state.rtcDriftSeconds * 1000);
  const availableToDispense = state.schedule.some((dose) =>
    !state.dispensedIds.includes(dose.occurrence_id)
    && !state.takenIds.includes(dose.occurrence_id));
  const availableToTake = state.dispensedIds.some((id) => !state.takenIds.includes(id));

  return (
    <main className="app-shell">
      <header className="topbar">
        <div>
          <div className="eyebrow">DOSIA · IOT / SIMULACIÓN</div>
          <h1>Gemelo digital del pastillero</h1>
          <p>Visualización y pruebas seguras; no controla hardware físico.</p>
        </div>
        <div className={`connection-pill ${connected ? "online" : "offline"}`}>
          <span className="connection-dot" />
          {state.demoOffline ? "Modo Demo Offline" : connected ? "WebSocket conectado" : "Sin conexión"}
        </div>
      </header>

      <section className="dashboard">
        <div className="scene-card">
          <div className="scene-heading">
            <div>
              <span className="eyebrow">DISPOSITIVO {DEVICE_ID}</span>
              <h2>Pastillero de seis compartimentos</h2>
            </div>
            <div className={`led-status ${ledState}`}>
              <span className="led-dot" />
              LED · {ledLabels[ledState]}
            </div>
          </div>
          <div className="scene">
            <DispenserScene ledState={ledState} dispensing={Boolean(dispensingOccurrenceId)} />
          </div>
          <div className="scene-footer">
            <span>RTC simulado: {rtc.toLocaleTimeString()}</span>
            <label>
              Deriva RTC
              <select
                value={state.rtcDriftSeconds}
                onChange={(event) => setRtcDrift(Number(event.target.value))}
              >
                <option value={0}>0 s</option>
                <option value={30}>+30 s</option>
                <option value={120}>+120 s</option>
                <option value={-120}>−120 s</option>
              </select>
            </label>
          </div>
        </div>

        <aside className="side-column">
          <section className="panel status-panel">
            <div className="panel-title">
              <div>
                <span className="eyebrow">TELEMETRÍA</span>
                <h2>Estado del dispositivo</h2>
              </div>
              <span className={`status-tag ${ledState}`}>{ledLabels[ledState]}</span>
            </div>
            <div className="metric-grid">
              <div className="metric">
                <span>Batería</span>
                <strong>{state.batteryPercent}%</strong>
                <div className="battery-track"><i style={{ width: `${state.batteryPercent}%` }} /></div>
              </div>
              <div className="metric">
                <span>Autonomía estimada</span>
                <strong>{(state.batteryPercent * 0.96).toFixed(1)} h</strong>
              </div>
              <div className="metric">
                <span>Conectividad</span>
                <strong>{connected ? "Online" : "Offline"}</strong>
              </div>
              <div className="metric">
                <span>Eventos por sincronizar</span>
                <strong>{state.outbox.length}</strong>
              </div>
            </div>
            {connectionError && <p className="connection-error">{connectionError}</p>}
            <p className="safety-note">
              La batería, el sensor y el carrusel son simulados. Una dosis solo se registra como tomada
              cuando se pulsa “Simular retiro”.
            </p>
          </section>

          <section className="panel actions-panel">
            <div className="panel-title">
              <div>
                <span className="eyebrow">BANCO DE PRUEBAS</span>
                <h2>Inyectar eventos</h2>
              </div>
            </div>
            <div className="actions">
              <button
                className="action-button primary"
                onClick={simulateDispense}
                disabled={!availableToDispense || state.jammed || state.batteryPercent === 0}
              >
                Simular dispensado ahora
              </button>
              <button className="action-button primary" onClick={simulateTake} disabled={!availableToTake}>
                Simular retiro de pastilla
              </button>
              <button className="action-button" onClick={drainBattery} disabled={state.batteryPercent === 0}>
                Batería baja −20%
              </button>
              <button
                className="action-button"
                onClick={resetBattery}
                disabled={state.batteryPercent === 100}
              >
                Restablecer batería 100%
              </button>
              {state.jammed ? (
                <button className="action-button" onClick={clearJam}>Liberar atasco</button>
              ) : (
                <button className="action-button danger" onClick={simulateJam}>Simular atasco</button>
              )}
              <button
                className={`action-button ${state.demoOffline ? "primary" : ""}`}
                onClick={() => setDemoOffline(!state.demoOffline)}
              >
                {state.demoOffline ? "Reconectar" : "Modo Demo Offline"}
              </button>
            </div>
          </section>

          <section className="panel schedule-panel">
            <div className="panel-title">
              <div>
                <span className="eyebrow">ORDEN BACKEND → GEMELO</span>
                <h2>Próximas dosis</h2>
              </div>
              <span className="count-badge">{state.schedule.length}</span>
            </div>
            {state.schedule.length ? (
              <ul className="dose-list">
                {state.schedule.slice(0, 5).map((dose) => {
                  const dispensed = state.dispensedIds.includes(dose.occurrence_id);
                  const taken = state.takenIds.includes(dose.occurrence_id);
                  return (
                    <li key={dose.occurrence_id}>
                      <span className={`dose-icon ${taken ? "taken" : dispensed ? "dispensed" : ""}`}>
                        {taken ? "✓" : dispensed ? "●" : "○"}
                      </span>
                      <span className="dose-copy">
                        <strong>{dose.medication_name}</strong>
                        <small>{dose.dose_label} · {localTime(dose.scheduled_at)}</small>
                      </span>
                      <span className="dose-state">{taken ? "Tomada" : dispensed ? "Retirar" : "Programada"}</span>
                    </li>
                  );
                })}
              </ul>
            ) : (
              <p className="empty-state">Sin horarios sincronizados. Registra el dispositivo y agrega un medicamento.</p>
            )}
          </section>
        </aside>
      </section>

      <section className="panel console-panel">
        <div className="panel-title">
          <div>
            <span className="eyebrow">WEBSOCKET · JSON</span>
            <h2>Consola de eventos</h2>
          </div>
          <span className="count-badge">{state.console.length}/10</span>
        </div>
        <div className="console-log" aria-live="polite">
          {state.console.length ? state.console.map((entry, index) => (
            <div className="console-line" key={`${entry.at}-${index}`}>
              <time>{entry.at}</time>
              <strong className={entry.direction.toLowerCase()}>{entry.direction}</strong>
              <code>{entry.message}</code>
            </div>
          )) : <p className="empty-state">Los mensajes JSON aparecerán aquí.</p>}
        </div>
      </section>
    </main>
  );
}
