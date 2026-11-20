export function todayIn(tz) {
  return new Intl.DateTimeFormat("en-CA", { timeZone: tz, year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date());
}

export function addDays(date, n) {
  const d = new Date(`${date}T12:00:00Z`);
  d.setUTCDate(d.getUTCDate() + n);
  return d.toISOString().slice(0, 10);
}

export function weekStart(date) {
  const d = new Date(`${date}T12:00:00Z`);
  return addDays(date, -((d.getUTCDay() + 6) % 7));
}

export function monthGrid(date) {
  const first = `${date.slice(0, 7)}-01`;
  const start = weekStart(first);
  return Array.from({ length: 42 }, (_, i) => addDays(start, i));
}

export function dayLabel(date, opts = { weekday: "short", day: "numeric", month: "short" }) {
  if (!date) return "—";
  return new Date(`${date}T12:00:00Z`).toLocaleDateString("en-IN", { ...opts, timeZone: "UTC" });
}

export function monthLabel(date) {
  return new Date(`${date}T12:00:00Z`).toLocaleDateString("en-IN", { month: "long", year: "numeric", timeZone: "UTC" });
}

export const toMin = (t) => {
  const [h, m] = String(t || "0:0").split(":").map(Number);
  return h * 60 + m;
};
export const fromMin = (n) => `${String(Math.floor(n / 60)).padStart(2, "0")}:${String(n % 60).padStart(2, "0")}`;

export const STATUS_TONE = {
  planned: "info",
  in_progress: "orange",
  report_pending: "warning",
  completed: "success",
  missed: "error",
  cancelled: "neutral",
};
export const PRIORITY_TONE = { urgent: "error", high: "orange", medium: "info", low: "neutral" };
export const LIVE_TONE = { moving: "success", idle: "warning", no_signal: "error", checked_out: "neutral", not_checked_in: "neutral" };
export const FU_TONE = { open: "info", in_progress: "orange", done: "success", cancelled: "neutral" };
export const ATT_TONE = { checked_in: "success", checked_out: "info", not_checked_in: "neutral", day_off: "neutral", on_leave: "warning", holiday: "info" };

// Hex values for Google Maps markers (map canvas can't read CSS vars).
export const HEX = { success: "#306E45", warning: "#C88A14", error: "#B23B3B", info: "#2F5E8C", orange: "#B4541E", neutral: "#7C837E" };

export const PRIORITIES = [
  ["urgent", "Urgent"],
  ["high", "High"],
  ["medium", "Medium"],
  ["low", "Low"],
];

export const RANGE_OPTIONS = [
  ["today", "Today"],
  ["week", "Week"],
  ["month", "Month"],
  ["custom", "Custom"],
];

export const pretty = (v) => (v == null || v === "" ? "—" : String(v));
