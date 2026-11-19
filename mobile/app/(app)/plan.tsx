import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useLocalSearchParams, useRouter } from "expo-router";
import { useState } from "react";
import { Linking, Pressable, RefreshControl, ScrollView, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { api, ApiError } from "@/src/api";
import { useSession } from "@/src/auth";
import MapView from "@/src/map/MapView";
import { DragList } from "@/src/plan/DragList";
import { TimeField, useCompanyNow } from "@/src/pickers";
import { useTheme } from "@/src/theme";
import { useToast } from "@/src/toast";
import { Banner, Button, Card, Chip, ErrorState, Icon, Input, radius, ScreenHeader, SectionTitle, Sheet, Skeleton, space, T } from "@/src/ui";
import { Pill } from "@/src/visits/components";
import { addDays, FollowUp, Meeting, priorityColor, statusColor } from "@/src/visits/types";

type PlanStop = { position: number; meeting: Meeting; done: boolean; eta: string | null; leave_by: string | null; start: string | null; end: string | null; travel_km: number | null; travel_min: number | null; conflict: string | null };
type Totals = { km: number; drive_min: number; site_min: number; depart: string; day_end: string };
type Plan = {
  employee: { id: string; name: string };
  date: string;
  is_today: boolean;
  start_point: "office" | "home" | "current";
  start_time: string;
  travel_mode: "car" | "two_wheeler";
  mode: "shortest" | "fastest" | "balanced";
  origin: { label: string; lat: number | null; lng: number | null };
  route_error: string | null;
  totals: Totals | null;
  comparisons: Record<string, Totals>;
  optimised: { label: string; mode: string } | null;
  optimiser_label: string;
  why: string | null;
  conflicts: string[];
  stops: PlanStop[];
  route: [number, number][] | null;
  needs_rescheduling: { meeting_id: string; customer_name: string; start_time: string; from_date: string }[];
  removed: { meeting_id: string; customer_name: string; start_time: string }[];
  pending_tasks: FollowUp[];
  status: string;
  status_label: string;
  approval: { by: { name: string }; comment: string | null } | null;
  update_note: string | null;
  approval_required: boolean;
  late: { minutes: number } | null;
  can_approve: boolean;
};
type Draft = { id: string; summary: string; skipped: string[]; include: { meeting: Meeting; reason: string }[]; excluded: Meeting[]; add_follow_ups: { follow_up_id: string; customer_name: string; reason: string }[] };

const MODES = [["shortest", "Shortest"], ["fastest", "Fastest"], ["balanced", "Balanced"]] as const;
const hm = (m: number) => (m >= 60 ? `${Math.floor(m / 60)} h ${m % 60} min` : `${m} min`);

function navUrl(points: { lat: number; lng: number }[], mode: string, origin?: { lat: number | null; lng: number | null }) {
  const dest = points[points.length - 1];
  const way = points.slice(0, -1).map((p) => `${p.lat},${p.lng}`).join("|");
  const o = origin?.lat != null ? `&origin=${origin.lat},${origin.lng}` : "";
  return `https://www.google.com/maps/dir/?api=1${o}&destination=${dest.lat},${dest.lng}${way ? `&waypoints=${encodeURIComponent(way)}` : ""}&travelmode=${mode === "two_wheeler" ? "two-wheeler" : "driving"}`;
}

export default function PlanScreen() {
  const params = useLocalSearchParams<{ employee?: string; date?: string }>();
  const { user, company } = useSession();
  const ai: Partial<Record<string, boolean>> = company.ai_features ?? {};
  const employee = params.employee ?? user.id;
  const [day, setDay] = useState<string>(params.date ?? "today");
  const [view, setView] = useState<"list" | "map" | "timeline">("list");
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [dropped, setDropped] = useState<string[]>([]);
  const [sheet, setSheet] = useState<null | "late" | "changes">(null);
  const [text, setText] = useState("");
  const [scroll, setScroll] = useState(true);
  const router = useRouter();
  const qc = useQueryClient();
  const toast = useToast();
  const insets = useSafeAreaInsets();
  const { colors } = useTheme();
  const { today } = useCompanyNow();
  const key = ["plan", employee, day, view === "map"];
  const q = useQuery({ queryKey: key, queryFn: () => api<Plan>(`/plans/${employee}/${day}${view === "map" ? "?route=true" : ""}`), refetchInterval: (qq) => (qq.state.error ? false : day === "today" ? 15000 : false), retry: (n, e) => !(e instanceof ApiError && e.status < 500) && n < 2 });
  const p = q.data;
  const base = `/plans/${employee}/${day}`;

  const run = async (k: string, fn: () => Promise<unknown>, ok?: string) => {
    setBusy(k);
    setError(null);
    try {
      const res = await fn();
      if (res && typeof res === "object" && "stops" in (res as object)) qc.setQueryData(key, res);
      qc.invalidateQueries({ queryKey: ["plan", employee] });
      qc.invalidateQueries({ queryKey: ["plans-awaiting"] });
      if (ok) toast(ok);
      return res;
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong");
    } finally {
      setBusy(null);
    }
  };
  const patch = (body: object) => run("settings", () => api(base, { method: "PATCH", body }));
  const isMine = employee === user.id;
  const remaining = (p?.stops ?? []).filter((s) => !s.done);
  const pts = remaining.map((s) => ({ lat: s.meeting.site.lat!, lng: s.meeting.site.lng! })).filter((x) => x.lat != null);

  return (
    <View style={{ flex: 1, backgroundColor: colors.surface }} testID="plan-screen">
      <ScreenHeader title="Day plan" subtitle={p ? `${p.employee.name} · ${p.date}` : undefined} back />
      <View style={{ height: 56, borderBottomWidth: 1, borderBottomColor: colors.divider }}>
        <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: space.sm, paddingHorizontal: space.lg, alignItems: "center" }}>
          <Chip label="Today" selected={day === "today" || (!!today && day === today)} onPress={() => setDay("today")} testID="plan-day-today" />
          <Chip label="Tomorrow" selected={day === "tomorrow" || (!!today && day === addDays(today, 1))} onPress={() => setDay("tomorrow")} testID="plan-day-tomorrow" />
          {day !== "today" && day !== "tomorrow" && !!today && day !== today && day !== addDays(today, 1) ? <Chip label={day} selected onPress={() => {}} testID="plan-day-other" /> : null}
          <View style={{ width: 1, height: 24, backgroundColor: colors.border }} />
          {(["list", "map", "timeline"] as const).map((v) => (
            <Chip key={v} label={v[0].toUpperCase() + v.slice(1)} selected={view === v} onPress={() => setView(v)} testID={`plan-view-${v}`} />
          ))}
        </ScrollView>
      </View>
      {q.isLoading ? (
        <View style={{ padding: space.lg, gap: space.md }}>
          <Skeleton height={120} />
          <Skeleton height={200} />
        </View>
      ) : q.error || !p ? (
        <ErrorState message={(q.error as Error)?.message ?? "Not found"} onRetry={() => q.refetch()} />
      ) : (
        <ScrollView scrollEnabled={scroll} contentContainerStyle={{ padding: space.lg, gap: space.lg, paddingBottom: insets.bottom + space.xl }} refreshControl={<RefreshControl refreshing={q.isRefetching} onRefresh={() => { q.refetch(); }} tintColor={colors.brandPrimary} />}>
          <View style={{ flexDirection: "row", alignItems: "center", gap: space.sm, flexWrap: "wrap" }}>
            <Pill label={p.status_label} color={p.status === "changes_requested" ? colors.error : p.status.startsWith("approved") ? colors.success : p.status === "submitted" ? colors.warning : colors.muted} testID="plan-status" />
            {p.update_note ? <T variant="caption" color="muted" testID="plan-update-note">{p.update_note}</T> : null}
          </View>
          {p.approval?.comment ? <Banner tone="warning" message={`${p.approval.by.name}: ${p.approval.comment}`} testID="plan-approval-comment" /> : null}
          {error ? <Banner message={error} testID="plan-error" /> : null}
          {p.route_error ? <Banner tone="warning" message={p.route_error} testID="plan-route-error" /> : null}

          <Card style={{ gap: space.md }} testID="plan-settings-card">
            <T variant="label" color="onSurfaceTertiary">Start point</T>
            <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: space.sm }}>
              {([["office", "Office"], ["home", "Home"], ["current", "Current location"]] as const).map(([k, l]) => (
                <Chip key={k} label={l} selected={p.start_point === k} onPress={() => patch({ start_point: k })} testID={`plan-start-${k}`} />
              ))}
            </ScrollView>
            <T variant="caption" color="muted" testID="plan-origin-label">{p.origin.label}</T>
            <TimeField label="Start time" value={p.start_time} onChange={(v) => patch({ start_time: v })} testID="plan-start-time" />
            <T variant="label" color="onSurfaceTertiary">Travel mode</T>
            <View style={{ flexDirection: "row", gap: space.sm }}>
              <Chip label="Car" selected={p.travel_mode === "car"} onPress={() => patch({ travel_mode: "car" })} testID="plan-travel-car" />
              <Chip label="Two-wheeler" selected={p.travel_mode === "two_wheeler"} onPress={() => patch({ travel_mode: "two_wheeler" })} testID="plan-travel-two-wheeler" />
            </View>
            <T variant="label" color="onSurfaceTertiary">Optimise for</T>
            <View style={{ flexDirection: "row", gap: space.sm }}>
              {MODES.map(([k, l]) => (
                <Chip key={k} label={l} selected={p.mode === k} onPress={() => patch({ mode: k })} testID={`plan-mode-${k}`} />
              ))}
            </View>
            <Button label="Optimise" icon="zap" loading={busy === "opt"} disabled={!!busy} onPress={() => run("opt", () => api(`${base}/optimise`, { method: "POST", body: { mode: p.mode } }), "Plan optimised")} testID="plan-optimise-button" />
          </Card>

          {p.totals ? (
            <Card style={{ gap: space.sm }} testID="plan-totals">
              <View style={{ flexDirection: "row", flexWrap: "wrap", gap: space.lg }}>
                {[["Distance", `${p.totals.km} km`], ["Driving", hm(p.totals.drive_min)], ["On site", hm(p.totals.site_min)], ["Leave at", p.totals.depart], ["Day ends", p.totals.day_end]].map(([l, v]) => (
                  <View key={l}>
                    <T variant="caption" color="muted">{l}</T>
                    <T variant="heading" testID={`plan-total-${l.toLowerCase().replace(/ /g, "-")}`}>{v}</T>
                  </View>
                ))}
              </View>
              {p.optimised ? <T variant="caption" color="muted" testID="plan-optimiser-label">{p.optimised.label} · {p.optimised.mode}</T> : null}
              {Object.keys(p.comparisons).length > 1 ? (
                <View style={{ gap: 2 }} testID="plan-comparisons">
                  {Object.entries(p.comparisons).map(([m, t]) => (
                    <T key={m} variant="caption" color="onSurfaceSecondary">{m[0].toUpperCase() + m.slice(1)}: {t.km} km · {hm(t.drive_min)} driving · ends {t.day_end}</T>
                  ))}
                </View>
              ) : null}
              {p.why ? <T color="onSurfaceSecondary" testID="plan-why-text">{p.why}</T> : null}
              {p.optimised && ai.why_order !== false ? <Button label="Why this order" variant="ghost" icon="help-circle" compact loading={busy === "why"} onPress={() => run("why", async () => { await api(`${base}/why`, { method: "POST" }); })} testID="plan-why-button" /> : null}
            </Card>
          ) : null}
          {p.conflicts.map((c, i) => (
            <Banner key={i} message={c} testID={`plan-conflict-${i}`} />
          ))}

          <View style={{ flexDirection: "row", flexWrap: "wrap", gap: space.sm }}>
            {!!today && p.date === addDays(today, 1) && ai.plan_ai !== false ? <Button label="Plan tomorrow with AI" icon="cpu" variant="secondary" loading={busy === "ai"} disabled={!!busy} onPress={async () => { const d = (await run("ai", () => api<Draft>(`${base}/ai-draft`, { method: "POST", body: {} }))) as Draft | undefined; if (d) { setDropped([]); setDraft(d); } }} testID="plan-ai-button" style={{ flexGrow: 1 }} /> : null}
            {p.is_today && isMine ? <Button label="Running late" icon="clock" variant="outline" onPress={() => { setText(String(p.late?.minutes ?? 15)); setSheet("late"); }} testID="plan-running-late-button" style={{ flexGrow: 1 }} /> : null}
            {pts.length ? <Button label="Navigate full route" icon="navigation" variant="outline" onPress={() => Linking.openURL(navUrl(pts, p.travel_mode, p.is_today ? undefined : p.origin))} testID="plan-navigate-route-button" style={{ flexGrow: 1 }} /> : null}
          </View>
          {p.late ? <T color="warning" testID="plan-late-note">Running {p.late.minutes} min late: times are shifted.</T> : null}

          {p.needs_rescheduling.length ? (
            <View testID="plan-needs-rescheduling">
              <SectionTitle>Needs rescheduling</SectionTitle>
              {p.needs_rescheduling.map((n) => (
                <Pressable key={n.meeting_id} onPress={() => router.push(`/meeting/${n.meeting_id}`)} style={{ padding: space.md, borderRadius: radius.md, borderWidth: 1, borderColor: colors.warning, marginBottom: space.sm }}>
                  <T variant="bodyStrong">{n.customer_name}</T>
                  <T variant="caption" color="muted">Fixed {n.start_time} on {n.from_date} was not completed</T>
                  <Button label="Dismiss" compact variant="ghost" onPress={() => run("dismiss", () => api(`${base}/needs-rescheduling/${n.meeting_id}/dismiss`, { method: "POST" }))} testID={`plan-dismiss-reschedule-${n.meeting_id}`} />
                </Pressable>
              ))}
            </View>
          ) : null}

          <View>
            <SectionTitle>{`Stops (${p.stops.length})`}</SectionTitle>
            {p.stops.length === 0 ? <T color="muted">No meetings on this day.</T> : null}
            {view === "map" ? (
              <View style={{ height: 380, borderRadius: radius.lg, overflow: "hidden" }}>
                <MapView
                  markers={p.stops.filter((s) => s.meeting.site.lat != null).map((s) => ({ id: s.meeting.id, lat: s.meeting.site.lat!, lng: s.meeting.site.lng!, label: `${s.position}. ${s.meeting.customer.name}`, color: priorityColor(colors, s.meeting.priority) }))}
                  route={p.route ? { points: p.route, stops: pts.map((x) => [x.lat, x.lng] as [number, number]), color: colors.brandPrimary } : null}
                  fitKey={`${p.date}-${p.stops.map((s) => s.meeting.id).join()}`}
                  onMarkerPress={(id) => router.push(`/meeting/${id}`)}
                  testID="plan-map"
                />
              </View>
            ) : view === "timeline" ? (
              <View style={{ gap: 0 }} testID="plan-timeline">
                {p.stops.map((s) => (
                  <View key={s.meeting.id} style={{ flexDirection: "row", gap: space.md }}>
                    <View style={{ width: 52, alignItems: "flex-end" }}>
                      <T variant="bodyStrong">{s.start ?? s.meeting.start_time}</T>
                      {s.end ? <T variant="caption" color="muted">{s.end}</T> : null}
                    </View>
                    <View style={{ alignItems: "center" }}>
                      <View style={{ width: 12, height: 12, borderRadius: 6, backgroundColor: statusColor(colors, s.meeting.status), marginTop: 4 }} />
                      <View style={{ width: 2, flex: 1, backgroundColor: colors.divider }} />
                    </View>
                    <View style={{ flex: 1, paddingBottom: space.lg, gap: 2 }} testID={`plan-timeline-${s.meeting.id}`}>
                      {s.leave_by && s.travel_min != null ? <T variant="caption" color="muted">Leave {s.leave_by} · {s.travel_min} min · {s.travel_km} km</T> : null}
                      <T variant="bodyStrong">{s.meeting.customer.name}</T>
                      <T variant="caption" color="muted">{s.meeting.duration_min} min · {s.meeting.timing === "fixed" ? `Fixed ${s.meeting.start_time}` : "Flexible"}</T>
                    </View>
                  </View>
                ))}
              </View>
            ) : (
              <DragList
                items={p.stops}
                keyOf={(s) => s.meeting.id}
                canMove={(s) => !s.done}
                onDragActive={(a) => setScroll(!a)}
                onReorder={(ids) => run("order", () => api(`${base}/order`, { method: "PUT", body: { meeting_ids: ids } }))}
                testID="plan-stop-list"
                render={(s) => (
                  <View testID={`plan-stop-${s.meeting.id}`} style={{ padding: space.md, gap: 4, borderRadius: radius.lg, borderWidth: 1, borderColor: s.conflict ? colors.error : colors.border, backgroundColor: colors.surfaceSecondary, opacity: s.done ? 0.6 : 1 }}>
                    <View style={{ flexDirection: "row", alignItems: "center", gap: space.sm }}>
                      <T variant="heading" style={{ fontSize: 15 }}>{s.position}.</T>
                      <T variant="bodyStrong" numberOfLines={1} style={{ flex: 1 }} onPress={() => router.push(`/meeting/${s.meeting.id}`)}>{s.meeting.customer.name}</T>
                      {s.meeting.site.lat != null && !s.done ? (
                        <Pressable onPress={() => Linking.openURL(navUrl([{ lat: s.meeting.site.lat!, lng: s.meeting.site.lng! }], p.travel_mode))} hitSlop={8} testID={`plan-navigate-${s.meeting.id}`} accessibilityLabel="Navigate">
                          <Icon name="navigation" size={18} color="brandPrimary" />
                        </Pressable>
                      ) : null}
                    </View>
                    <View style={{ flexDirection: "row", flexWrap: "wrap", gap: space.sm }}>
                      <Pill label={s.meeting.timing === "fixed" ? `Fixed ${s.meeting.start_time}` : "Flexible"} color={s.meeting.timing === "fixed" ? colors.accent : colors.muted} />
                      <Pill label={s.meeting.priority_label} color={priorityColor(colors, s.meeting.priority)} />
                      {s.done ? <Pill label={s.meeting.status_label} color={statusColor(colors, s.meeting.status)} /> : null}
                    </View>
                    {s.eta ? <T variant="caption" color="onSurfaceSecondary" testID={`plan-stop-eta-${s.meeting.id}`}>ETA {s.eta} · leave by {s.leave_by} · {s.travel_min} min · {s.travel_km} km</T> : null}
                    {s.meeting.carried_from_label ? <T variant="caption" color="warning">{s.meeting.carried_from_label}</T> : null}
                    {s.meeting.repeat_label ? <T variant="caption" color="muted">↻ {s.meeting.repeat_label}</T> : null}
                    {s.conflict ? <T variant="caption" color="error" testID={`plan-stop-conflict-${s.meeting.id}`}>{s.conflict}</T> : null}
                    {p.can_approve && !s.done && s.meeting.timing !== "fixed" ? <Button label="Remove from plan" compact variant="ghost" onPress={() => run("rm", () => api(`${base}/stops/${s.meeting.id}/remove`, { method: "POST" }))} testID={`plan-remove-${s.meeting.id}`} /> : null}
                  </View>
                )}
              />
            )}
          </View>

          {p.removed.length ? (
            <View testID="plan-removed-stops">
              <SectionTitle>Removed from plan</SectionTitle>
              {p.removed.map((r) => (
                <View key={r.meeting_id} style={{ flexDirection: "row", alignItems: "center", gap: space.sm, padding: space.md, borderRadius: radius.md, borderWidth: 1, borderColor: colors.border, marginBottom: space.sm }}>
                  <View style={{ flex: 1 }}>
                    <T variant="bodyStrong">{r.customer_name}</T>
                    <T variant="caption" color="muted">Scheduled {r.start_time}</T>
                  </View>
                  <Button label="Add back" compact variant="outline" onPress={() => run("restore", () => api(`${base}/stops/${r.meeting_id}/restore`, { method: "POST" }))} testID={`plan-restore-${r.meeting_id}`} />
                </View>
              ))}
            </View>
          ) : null}

          {p.pending_tasks.length ? (
            <View testID="plan-pending-tasks">
              <SectionTitle>Pending tasks</SectionTitle>
              {p.pending_tasks.map((f) => (
                <View key={f.id} style={{ flexDirection: "row", alignItems: "center", gap: space.sm, padding: space.md, borderRadius: radius.md, borderWidth: 1, borderColor: f.overdue ? colors.error : colors.border, marginBottom: space.sm }}>
                  <View style={{ flex: 1 }}>
                    <T variant="bodyStrong">{f.customer.name}</T>
                    <T variant="caption" color={f.overdue ? "error" : "muted"}>Follow-up due {f.date} {f.time}{f.overdue ? " · Overdue" : ""}</T>
                  </View>
                  <Button label="Add to plan" compact variant="outline" onPress={() => run("add", () => api(`${base}/pending/${f.id}/add`, { method: "POST" }), "Added to the plan")} testID={`plan-add-pending-${f.id}`} />
                </View>
              ))}
            </View>
          ) : null}

          {p.approval_required ? (
            p.can_approve ? (
              p.status === "submitted" ? (
                <View style={{ gap: space.sm }}>
                  <Button label="Approve plan" icon="check" onPress={() => run("approve", () => api(`${base}/approve`, { method: "POST" }), "Plan approved")} testID="plan-approve-button" />
                  <Button label="Request changes" variant="outline" onPress={() => { setText(""); setSheet("changes"); }} testID="plan-request-changes-button" />
                </View>
              ) : null
            ) : isMine && p.status !== "submitted" ? (
              <Button label="Submit for approval" icon="send" onPress={() => run("submit", () => api(`${base}/submit`, { method: "POST" }), "Plan submitted")} testID="plan-submit-button" />
            ) : null
          ) : null}
        </ScrollView>
      )}

      <Sheet visible={!!draft} onClose={() => setDraft(null)} title="AI draft plan" testID="plan-ai-draft-sheet">
        {draft ? (
          <ScrollView contentContainerStyle={{ gap: space.md }}>
            <T color="onSurfaceSecondary" testID="plan-ai-summary">{draft.summary}</T>
            {draft.skipped.map((s, i) => (
              <Banner key={i} tone="warning" message={s} testID={`plan-ai-skipped-${i}`} />
            ))}
            <T variant="label" color="muted">Keep (tap to drop)</T>
            {draft.include.map(({ meeting: m, reason }) => {
              const off = dropped.includes(m.id);
              return (
                <Pressable key={m.id} disabled={m.timing === "fixed"} onPress={() => setDropped(off ? dropped.filter((x) => x !== m.id) : [...dropped, m.id])} testID={`plan-ai-include-${m.id}`} style={{ padding: space.sm, borderRadius: radius.md, borderWidth: 1, borderColor: colors.border, opacity: off ? 0.4 : 1 }}>
                  <T variant="bodyStrong">{m.customer.name} · {m.timing === "fixed" ? `Fixed ${m.start_time}` : m.priority_label}</T>
                  {reason ? <T variant="caption" color="muted">{reason}</T> : null}
                </Pressable>
              );
            })}
            {draft.add_follow_ups.map((a) => (
              <T key={a.follow_up_id} color="success">+ {a.customer_name} (follow-up){a.reason ? ` · ${a.reason}` : ""}</T>
            ))}
            {draft.excluded.map((m) => (
              <T key={m.id} color="muted">− {m.customer.name}: not in the draft (carries forward)</T>
            ))}
            <Button label="Apply" loading={busy === "apply"} onPress={async () => { const r = await run("apply", () => api(`${base}/ai-draft/${draft.id}/apply`, { method: "POST", body: { drop: dropped } }), "AI plan applied"); if (r) setDraft(null); }} testID="plan-ai-apply-button" />
            <T variant="caption" color="muted">Edit: tap stops above to drop them before applying. You can reorder after applying.</T>
            <Button label="Discard" variant="outline" onPress={async () => { await api(`${base}/ai-draft/${draft.id}`, { method: "DELETE" }); setDraft(null); }} testID="plan-ai-discard-button" />
          </ScrollView>
        ) : null}
      </Sheet>
      <Sheet visible={sheet === "late"} onClose={() => setSheet(null)} title="Running late" testID="plan-late-sheet">
        <View style={{ gap: space.md }}>
          <Input label="How many minutes late?" value={text} onChangeText={setText} keyboardType="number-pad" testID="plan-late-minutes-input" />
          <Button label="Update ETAs" onPress={async () => { await run("late", () => api(`${base}/running-late`, { method: "POST", body: { minutes: Number(text) || 0 } })); setSheet(null); }} testID="plan-late-submit-button" />
        </View>
      </Sheet>
      <Sheet visible={sheet === "changes"} onClose={() => setSheet(null)} title="Request changes" testID="plan-changes-sheet">
        <View style={{ gap: space.md }}>
          <Input label="Comment" value={text} onChangeText={setText} multiline testID="plan-changes-comment-input" />
          <Button label="Send" disabled={!text.trim()} onPress={async () => { await run("changes", () => api(`${base}/request-changes`, { method: "POST", body: { comment: text } }), "Changes requested"); setSheet(null); }} testID="plan-changes-submit-button" />
        </View>
      </Sheet>
    </View>
  );
}
