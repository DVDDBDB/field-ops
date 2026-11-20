import { ThemeColors } from "@/src/theme";

export type VisitFix = {
  at: string;
  time: string;
  lat: number | null;
  lng: number | null;
  accuracy?: number | null;
  distance_m: number | null;
  within_radius?: boolean;
  flag?: string | null;
  reason?: string | null;
  synced_later?: boolean;
  time_on_site_min?: number;
  time_on_site_label?: string;
  auto?: boolean;
};

export type Contact = { id: string; name: string; designation: string; phone: string; email: string };
export type MeetingStatus = "planned" | "in_progress" | "report_pending" | "completed" | "missed" | "cancelled";
export type Priority = "urgent" | "high" | "medium" | "low";

export type Report = {
  custom?: { form_id: string; version: number; answers: Record<string, unknown>; labels: Record<string, string> } | null;
  notes: string;
  work_completed: string;
  requirements: string;
  outcome: string;
  outcome_label: string;
  submitted_at: string | null;
  submitted_time: string | null;
  submitted_by: { id: string; name: string } | null;
  synced_later?: boolean;
  transcript?: string | null;
  edited_at: string | null;
  edited_by: { id: string; name: string } | null;
};

export type Meeting = {
  id: string;
  customer: { id: string; name: string };
  site: { id: string; name: string; address: string; lat: number | null; lng: number | null; radius_m: number };
  contact: Contact | null;
  purpose: string;
  priority: Priority;
  priority_label: string;
  status: MeetingStatus;
  status_label: string;
  date: string;
  start_time: string;
  end_time: string;
  duration_min: number;
  timing: "fixed" | "flexible";
  employee: { id: string; name: string };
  arrival: VisitFix | null;
  departure: VisitFix | null;
  report: Report | null;
  cancel: { reason: string; at: string; by: { name: string } | null } | null;
  time_on_site_label: string | null;
  is_demo: boolean;
  carried_from_label: string | null;
  unassigned: boolean;
  urgent: { status: "pending" | "accepted" | "declined"; reason: string | null } | null;
  repeat_label: string | null;
};

export type FileItem = {
  id: string;
  name: string;
  kind: "photo" | "document" | "voice";
  content_type: string;
  size: number;
  size_label: string;
  uploader: { id: string; name: string };
  date: string;
  time: string;
  duration_s: number | null;
  synced_later: boolean;
  url: string;
};

export type FollowUp = {
  id: string;
  customer: { id: string; name: string };
  meeting_id: string | null;
  date: string;
  time: string;
  remarks: string;
  responsible: { id: string; name: string };
  status: "open" | "in_progress" | "done" | "cancelled";
  status_label: string;
  overdue: boolean;
  is_demo: boolean;
  repeat_label?: string | null;
};

export type AiSuggestion = { id: string; title: string; date: string; time: string; remarks: string; evidence: string; status: string; responsible?: { id: string; name: string } };
export type AiFill = {
  transcript: string;
  transcripts: { file_id: string; name: string; text: string }[];
  fields: { notes: string; work_completed: string; requirements: string; outcome: string | null } | null;
  warnings: string[];
  suggestions: AiSuggestion[];
  added: AiSuggestion[];
};

export type MeetingDetail = Meeting & {
  history: { type: string; label: string; reason: string | null; date: string; time: string }[];
  files: FileItem[];
  follow_ups: FollowUp[];
  customer_contacts: Contact[];
  can: { arrive: boolean; depart: boolean; report: boolean; edit_report: boolean; cancel: boolean; edit: boolean; assign: boolean; respond: boolean };
  ai_fill: AiFill | null;
  recurring: boolean;
};

export const STATUS_TONE: Record<string, "brand" | "success" | "warning" | "neutral"> = { lead: "brand", active: "success", on_hold: "warning", inactive: "neutral" };

export const PRIORITIES: { key: Priority; label: string }[] = [
  { key: "urgent", label: "Urgent" },
  { key: "high", label: "High" },
  { key: "medium", label: "Medium" },
  { key: "low", label: "Low" },
];

export const OUTCOMES = [
  { key: "interested", label: "Interested" },
  { key: "order_placed", label: "Order placed" },
  { key: "follow_up_needed", label: "Follow-up needed" },
  { key: "issue_resolved", label: "Issue resolved" },
  { key: "not_interested", label: "Not interested" },
  { key: "other", label: "Other" },
];

export const STATUS_LABELS: Record<MeetingStatus, string> = {
  planned: "Planned",
  in_progress: "In progress",
  report_pending: "Report pending",
  completed: "Completed",
  missed: "Missed",
  cancelled: "Cancelled",
};

export function priorityColor(c: ThemeColors, p: Priority): string {
  return { urgent: c.error, high: c.orange, medium: c.accent, low: c.muted }[p];
}

export function statusColor(c: ThemeColors, s: MeetingStatus): string {
  return { planned: c.accent, in_progress: c.orange, report_pending: c.warning, completed: c.success, missed: c.error, cancelled: c.muted }[s];
}

/** Local calendar helpers (dates are company-local YYYY-MM-DD strings). */
export function addDays(date: string, n: number): string {
  const d = new Date(`${date}T12:00:00Z`);
  d.setUTCDate(d.getUTCDate() + n);
  return d.toISOString().slice(0, 10);
}

export function dayLabel(date: string, today?: string): string {
  if (today && date === today) return "Today";
  if (today && date === addDays(today, 1)) return "Tomorrow";
  if (today && date === addDays(today, -1)) return "Yesterday";
  const d = new Date(`${date}T12:00:00Z`);
  return d.toLocaleDateString("en-IN", { weekday: "short", day: "numeric", month: "short", timeZone: "UTC" });
}

export function weekStart(date: string): string {
  const d = new Date(`${date}T12:00:00Z`);
  const wd = (d.getUTCDay() + 6) % 7; // Monday = 0
  return addDays(date, -wd);
}

export function metres(a: { lat: number; lng: number }, b: { lat: number; lng: number }) {
  const R = 6371008.8;
  const r = (x: number) => (x * Math.PI) / 180;
  const h = Math.sin(r(b.lat - a.lat) / 2) ** 2 + Math.cos(r(a.lat)) * Math.cos(r(b.lat)) * Math.sin(r(b.lng - a.lng) / 2) ** 2;
  return 2 * R * Math.asin(Math.sqrt(h));
}
