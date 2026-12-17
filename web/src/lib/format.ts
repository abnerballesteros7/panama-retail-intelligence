/** Hora y fecha siempre interpretadas en la zona horaria de Panamá. */
const PANAMA_TZ = "America/Panama";

export function getGreeting(date: Date = new Date()): string {
  const hour = Number(new Intl.DateTimeFormat("en-US", {
    hour: "numeric", hourCycle: "h23", timeZone: PANAMA_TZ,
  }).format(date));
  if (hour < 12) return "Buenos días";
  if (hour < 19) return "Buenas tardes";
  return "Buenas noches";
}

export function formatLongDate(date: Date = new Date()): string {
  return new Intl.DateTimeFormat("es-PA", {
    weekday: "long", day: "numeric", month: "long", year: "numeric",
    timeZone: PANAMA_TZ,
  }).format(date);
}

/** Etiqueta de atajo según plataforma, con fallback seguro para SSR. */
export function getShortcutLabel(): string {
  if (typeof navigator === "undefined") return "Ctrl K";
  return /Mac|iPhone|iPad|iPod/i.test(navigator.userAgent) ? "⌘ K" : "Ctrl K";
}

/** Fecha corta uniforme para Panamá: DD/MM/AAAA. */
export function formatDatePanama(value: string | Date | null | undefined): string {
  if (!value) return "—";
  const parsed = value instanceof Date
    ? value
    : new Date(/^\d{4}-\d{2}-\d{2}$/.test(value) ? `${value}T12:00:00` : value);
  if (Number.isNaN(parsed.getTime())) return String(value);
  return new Intl.DateTimeFormat("es-PA", {
    day: "2-digit", month: "2-digit", year: "numeric",
    timeZone: PANAMA_TZ,
  }).format(parsed);
}
