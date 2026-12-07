/** "2:00 p. m." en la hora LOCAL del dispositivo. */
export function formatLocalTime(iso: string): string {
  return new Date(iso).toLocaleTimeString("es-EC", { hour: "numeric", minute: "2-digit", hour12: true });
}
