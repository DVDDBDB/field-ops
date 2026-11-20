import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useLocalSearchParams, useRouter } from "expo-router";
import { useState } from "react";
import { Linking, RefreshControl, ScrollView, View } from "react-native";
import { TimeField } from "@/src/pickers";
import { DispatchCard } from "@/src/dispatch/DispatchCard";
import { UrgentResponse } from "@/src/dispatch/UrgentResponse";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { api } from "@/src/api";
import { useTheme } from "@/src/theme";
import { useToast } from "@/src/toast";
import { Banner, Button, Card, Chip, ErrorState, Input, ScreenHeader, SectionTitle, Sheet, Skeleton, space, T } from "@/src/ui";
import { Attachments } from "@/src/visits/attachments";
import { InfoLine, MeetingActions, Pill, SyncBanner, useEffectiveStatus } from "@/src/visits/components";
import { MeetingDetail, PRIORITIES, priorityColor, statusColor, STATUS_LABELS, VisitFix } from "@/src/visits/types";

function FixCard({ title, f, kind, testID }: { title: string; f: VisitFix | null; kind: "arrival" | "departure"; testID: string }) {
  if (!f) return null;
  return (
    <View style={{ gap: 4 }} testID={testID}>
      <T variant="bodyStrong">
        {title} {f.time}
        {f.synced_later ? " · Synced later" : ""}
      </T>
      {f.distance_m != null ? <T color="onSurfaceSecondary" testID={`${testID}-distance`}>{f.distance_m} m from site{kind === "arrival" && f.within_radius ? " · within radius" : ""}</T> : null}
      {kind === "departure" && f.time_on_site_label ? <T color="onSurfaceSecondary" testID={`${testID}-time-on-site`}>Time on site {f.time_on_site_label}{f.auto ? " · recorded with the report" : ""}</T> : null}
      {f.flag ? <Banner message={f.flag} testID={`${testID}-flag`} /> : null}
      {f.reason ? <T color="muted" testID={`${testID}-reason`}>Reason: {f.reason}</T> : null}
    </View>
  );
}

export default function MeetingScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const router = useRouter();
  const qc = useQueryClient();
  const toast = useToast();
  const insets = useSafeAreaInsets();
  const { colors } = useTheme();
  const q = useQuery({ queryKey: ["meeting", id], queryFn: () => api<MeetingDetail>(`/meetings/${id}`) });
  const [cancelOpen, setCancelOpen] = useState(false);
  const [edit, setEdit] = useState<null | { start_time: string; priority: string; timing: string; scope: string }>(null);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const m = q.data;
  const eff = useEffectiveStatus(m ?? ({ id, status: "planned" } as MeetingDetail));
  const refresh = () => {
    qc.invalidateQueries({ queryKey: ["meeting", id] });
    qc.invalidateQueries({ queryKey: ["meetings"] });
  };

  const cancel = async () => {
    setBusy(true);
    setError(null);
    try {
      const res = await api<MeetingDetail>(`/meetings/${id}/cancel`, { method: "POST", body: { reason } });
      qc.setQueryData(["meeting", id], res);
      qc.invalidateQueries({ queryKey: ["meetings"] });
      setCancelOpen(false);
      toast("Meeting cancelled");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  };

  const saveEdit = async () => {
    if (!edit) return;
    setBusy(true);
    setError(null);
    try {
      const res = await api<MeetingDetail>(`/meetings/${id}`, { method: "PATCH", body: edit });
      qc.setQueryData(["meeting", id], res);
      qc.invalidateQueries({ queryKey: ["meetings"] });
      qc.invalidateQueries({ queryKey: ["plan"] });
      setEdit(null);
      toast(edit.scope === "future" ? "This and future meetings updated" : "Meeting updated");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  };

  const endSeries = async () => {
    setBusy(true);
    setError(null);
    try {
      const res = await api<MeetingDetail>(`/meetings/${id}/end-series`, { method: "POST" });
      qc.setQueryData(["meeting", id], res);
      qc.invalidateQueries({ queryKey: ["meetings"] });
      qc.invalidateQueries({ queryKey: ["plan"] });
      setEdit(null);
      toast("Series ended after this meeting");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  };

  return (
    <View style={{ flex: 1, backgroundColor: colors.surface }} testID="meeting-detail-screen">
      <ScreenHeader title={m?.customer.name ?? "Meeting"} subtitle={m ? `${m.date} · ${m.start_time}–${m.end_time}` : undefined} back />
      {q.isLoading ? (
        <View style={{ padding: space.lg, gap: space.md }}>
          <Skeleton height={140} />
          <Skeleton height={100} />
        </View>
      ) : !m ? (
        <ErrorState message={(q.error as Error)?.message ?? "Not found"} onRetry={() => q.refetch()} />
      ) : (
        <ScrollView contentContainerStyle={{ padding: space.lg, gap: space.xl, paddingBottom: insets.bottom + space.xl }} refreshControl={<RefreshControl refreshing={q.isRefetching} onRefresh={() => { q.refetch(); }} tintColor={colors.brandPrimary} />}>
          <SyncBanner />
          <Card style={{ gap: space.sm }} testID="meeting-summary-card">
            <View style={{ flexDirection: "row", flexWrap: "wrap", gap: space.sm }}>
              <Pill label={m.priority_label} color={priorityColor(colors, m.priority)} testID="meeting-detail-priority" />
              <Pill label={eff.waiting ? `${STATUS_LABELS[eff.status]} · waiting to sync` : m.status_label} color={statusColor(colors, eff.status)} testID="meeting-detail-status" />
              <Pill label={m.timing === "fixed" ? "Fixed" : "Flexible"} color={colors.muted} />
              {m.is_demo ? <Pill label="Demo" color={colors.warning} /> : null}
            </View>
            {m.purpose ? <T variant="heading" testID="meeting-detail-purpose">{m.purpose}</T> : null}
            <InfoLine icon="clock" text={`${m.date} · ${m.start_time}–${m.end_time} (${m.duration_min} min)`} />
            <InfoLine icon="map-pin" text={`${m.site.name} · ${m.site.address || "No address"}`} testID="meeting-detail-address" />
            <InfoLine icon="crosshair" text={m.site.lat != null ? `${m.site.lat.toFixed(5)}, ${m.site.lng?.toFixed(5)} · radius ${m.site.radius_m} m` : "Add a map location for this site"} testID="meeting-detail-gps" />
            <InfoLine icon="user" text={m.unassigned ? "Unassigned" : `Assigned to ${m.employee.name}`} testID="meeting-detail-employee" />
            {m.contact ? <InfoLine icon="phone" text={`${m.contact.name}${m.contact.phone ? ` · ${m.contact.phone}` : ""}`} onPress={m.contact.phone ? () => Linking.openURL(`tel:${m.contact!.phone}`) : undefined} testID="meeting-detail-contact" /> : null}
            <Button label="Open customer" variant="ghost" icon="briefcase" onPress={() => router.push(`/customer/${m.customer.id}`)} testID="meeting-open-customer-button" />
          </Card>
          {m.can.respond ? (
            <Card style={{ gap: space.sm }} testID="urgent-response-card">
              <T variant="bodyStrong">Urgent visit assigned to you</T>
              <UrgentResponse meetingId={m.id} onDeclined={() => (router.canGoBack() ? router.back() : router.replace("/home"))} />
            </Card>
          ) : null}
          {m.can.assign ? <DispatchCard m={m} /> : null}

          <MeetingActions m={m} onDone={refresh} />

          {m.arrival || m.departure ? (
            <View>
              <SectionTitle>On-site record</SectionTitle>
              <Card style={{ gap: space.md }}>
                <FixCard title="Arrived" f={m.arrival} kind="arrival" testID="meeting-arrival" />
                <FixCard title="Departed" f={m.departure} kind="departure" testID="meeting-departure" />
              </Card>
            </View>
          ) : null}

          {m.cancel ? <Banner tone="warning" message={`Cancelled: ${m.cancel.reason}`} testID="meeting-cancel-reason" /> : null}

          {m.report ? (
            <View testID="meeting-report">
              <SectionTitle right={m.can.edit_report ? <Button label="Edit report" compact variant="ghost" icon="edit-2" onPress={() => router.push(`/report?meeting=${id}&edit=1`)} testID="meeting-edit-report-button" /> : undefined}>Report</SectionTitle>
              <Card style={{ gap: space.md }}>
                <Pill label={m.report.outcome_label} color={colors.brandPrimary} testID="meeting-report-outcome" />
                {[["Meeting notes", m.report.notes], ["Work completed", m.report.work_completed], ["Customer requirements", m.report.requirements]].map(([label, val]) =>
                  val ? (
                    <View key={label} style={{ gap: 2 }}>
                      <T variant="label" color="muted">{label}</T>
                      <T testID={`meeting-report-${label.toLowerCase().replace(/ /g, "-")}`}>{val}</T>
                    </View>
                  ) : null,
                )}
                {m.report.custom
                  ? Object.entries(m.report.custom.answers).map(([k, v]) => (
                      <View key={k} style={{ gap: 2 }} testID={`meeting-report-custom-${k}`}>
                        <T variant="label" color="muted">{m.report!.custom!.labels[k] ?? k}</T>
                        <T>{typeof v === "boolean" ? (v ? "Yes" : "No") : Array.isArray(v) ? v.join(", ") : /^[a-f0-9]{24}$/.test(String(v)) ? "Attached (see files)" : String(v)}</T>
                      </View>
                    ))
                  : null}
                {m.report.transcript ? (
                  <View style={{ gap: 2 }} testID="meeting-report-transcript">
                    <T variant="label" color="muted">Voice transcript</T>
                    <T color="onSurfaceSecondary">{m.report.transcript}</T>
                  </View>
                ) : null}
                <Attachments files={m.files} ownerId={m.id} testID="meeting-report-attachments" />
                <T variant="caption" color="muted" testID="meeting-report-meta">
                  Submitted {m.report.submitted_time} by {m.report.submitted_by?.name}
                  {m.report.synced_later ? " · Synced later" : ""}
                  {m.report.edited_by ? ` · Edited by ${m.report.edited_by.name}` : ""}
                </T>
              </Card>
            </View>
          ) : m.files.length ? (
            <View>
              <SectionTitle>Attachments</SectionTitle>
              <Attachments files={m.files} ownerId={m.id} />
            </View>
          ) : null}

          <View>
            <SectionTitle right={<Button label="Add follow-up" compact variant="ghost" icon="plus" onPress={() => router.push(`/follow-up-form?customer=${m.customer.id}&meeting=${id}`)} testID="meeting-add-follow-up-button" />}>Follow-ups</SectionTitle>
            {m.follow_ups.length === 0 ? <T color="muted">No follow-ups.</T> : null}
            {m.follow_ups.map((f) => (
              <T key={f.id} color={f.overdue ? "error" : "onSurface"} testID={`meeting-follow-up-${f.id}`}>
                {f.date} {f.time} · {f.responsible.name} · {f.status_label}
                {f.remarks ? ` · ${f.remarks}` : ""}
              </T>
            ))}
          </View>

          <View testID="meeting-history">
            <SectionTitle>History</SectionTitle>
            <Card style={{ gap: space.md }}>
              {m.history.map((h, i) => (
                <View key={i} style={{ gap: 2 }}>
                  <T variant="bodyStrong">{h.label}</T>
                  <T variant="caption" color="muted">
                    {h.date} {h.time}
                  </T>
                  {h.reason ? <T color="onSurfaceSecondary" testID={`meeting-history-reason-${i}`}>Reason: {h.reason}</T> : null}
                </View>
              ))}
            </Card>
          </View>
          {m.can.edit && eff.status === "planned" ? <Button label="Edit meeting" variant="outline" icon="edit-2" onPress={() => { setError(null); setEdit({ start_time: m.start_time, priority: m.priority, timing: m.timing, scope: "this" }); }} testID="meeting-edit-button" /> : null}
          {m.can.cancel && eff.status === "planned" ? <Button label="Cancel meeting" variant="danger" icon="x-circle" onPress={() => setCancelOpen(true)} testID="meeting-cancel-button" /> : null}
        </ScrollView>
      )}
      <Sheet visible={!!edit} onClose={() => setEdit(null)} title="Edit meeting" testID="meeting-edit-sheet">
        {edit ? (
          <View style={{ gap: space.md }}>
            {error ? <Banner message={error} testID="meeting-edit-error" /> : null}
            <TimeField label="Start time" value={edit.start_time} onChange={(v) => setEdit({ ...edit, start_time: v })} testID="meeting-edit-start" />
            <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: space.sm }}>
              {PRIORITIES.map((p) => (
                <Chip key={p.key} label={p.label} selected={edit.priority === p.key} onPress={() => setEdit({ ...edit, priority: p.key })} testID={`meeting-edit-priority-${p.key}`} />
              ))}
            </ScrollView>
            <View style={{ flexDirection: "row", gap: space.sm }}>
              <Chip label="Fixed" selected={edit.timing === "fixed"} onPress={() => setEdit({ ...edit, timing: "fixed" })} testID="meeting-edit-timing-fixed" />
              <Chip label="Flexible" selected={edit.timing === "flexible"} onPress={() => setEdit({ ...edit, timing: "flexible" })} testID="meeting-edit-timing-flexible" />
            </View>
            {m?.recurring ? (
              <View style={{ flexDirection: "row", gap: space.sm }}>
                <Chip label="This meeting only" selected={edit.scope === "this"} onPress={() => setEdit({ ...edit, scope: "this" })} testID="meeting-edit-scope-this" />
                <Chip label="This and future" selected={edit.scope === "future"} onPress={() => setEdit({ ...edit, scope: "future" })} testID="meeting-edit-scope-future" />
              </View>
            ) : null}
            <Button label="Save changes" loading={busy} onPress={saveEdit} testID="meeting-edit-save-button" />
            {m?.recurring ? <Button label="Stop repeating after this meeting" variant="danger" loading={busy} onPress={endSeries} testID="meeting-end-series-button" /> : null}
          </View>
        ) : null}
      </Sheet>
      <Sheet visible={cancelOpen} onClose={() => setCancelOpen(false)} title="Cancel meeting" testID="meeting-cancel-sheet">
        <View style={{ gap: space.md }}>
          {error ? <Banner message={error} /> : null}
          <Input label="Reason" value={reason} onChangeText={setReason} placeholder="e.g. Customer rescheduled" testID="meeting-cancel-reason-input" />
          <Button label="Cancel meeting" variant="danger" disabled={!reason.trim()} loading={busy} onPress={cancel} testID="meeting-cancel-confirm-button" />
        </View>
      </Sheet>
    </View>
  );
}
