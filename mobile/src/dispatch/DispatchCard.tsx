// Manager tools on a planned meeting: "Assign to…" / "Find best employee" (AI dispatcher) + Previous vs revised + conflict guard.
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { ScrollView, View } from "react-native";

import { api, ApiError } from "@/src/api";
import { Comparison, Preview } from "@/src/dispatch/Comparison";
import { SelectField } from "@/src/select";
import { useTheme } from "@/src/theme";
import { useToast } from "@/src/toast";
import { Banner, Button, Card, radius, SectionTitle, Sheet, Skeleton, space, T } from "@/src/ui";
import { MeetingDetail } from "@/src/visits/types";
import type { CustomerMeta } from "@/app/(app)/(tabs)/customers";

type Candidate = {
  rank: number;
  employee: { id: string; name: string };
  km: number;
  distance_label: string;
  eta_min: number | null;
  location_age_min: number;
  location_stale: boolean;
  status: string;
  remaining_stops: number;
  conflicts: string[];
  assigned_employee: boolean;
  reason: string;
};
type Ranking = { candidates: Candidate[]; message: string | null; route_error: string | null; ai_note: string | null; dispatch_id: string | null };

export function DispatchCard({ m }: { m: MeetingDetail }) {
  const { colors } = useTheme();
  const qc = useQueryClient();
  const toast = useToast();
  const meta = useQuery({ queryKey: ["customers-meta"], queryFn: () => api<CustomerMeta>("/customers/meta") });
  const [pick, setPick] = useState("");
  const [rankOpen, setRankOpen] = useState(false);
  const [ranking, setRanking] = useState<Ranking | null>(null);
  const [target, setTarget] = useState<{ id: string; name: string; dispatchId: string | null } | null>(null);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [lastName, setLastName] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const urgent = m.priority === "urgent";

  const find = async () => {
    setRankOpen(true);
    setRanking(null);
    setError(null);
    try {
      setRanking(await api<Ranking>(`/meetings/${m.id}/dispatch/candidates`, { method: "POST" }));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong");
    }
  };
  const openPreview = async (id: string, name: string, dispatchId: string | null) => {
    setTarget({ id, name, dispatchId });
    setLastName(name);
    setPreview(null);
    setError(null);
    setRankOpen(false);
    try {
      setPreview(await api<Preview>(`/meetings/${m.id}/assign/preview`, { method: "POST", body: { employee_id: id } }));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong");
    }
  };
  const assign = async (anyway: boolean) => {
    if (!target) return;
    setBusy(anyway ? "anyway" : "assign");
    setError(null);
    try {
      const r = await api<{ meeting: MeetingDetail }>(`/meetings/${m.id}/assign`, { method: "POST", body: { employee_id: target.id, dispatch_id: target.dispatchId, assign_anyway: anyway } });
      qc.setQueryData(["meeting", m.id], r.meeting);
      qc.invalidateQueries({ queryKey: ["meetings"] });
      qc.invalidateQueries({ queryKey: ["plan"] });
      toast(`Assigned to ${target.name}`);
      setTarget(null);
      setPick("");
    } catch (e) {
      setError(e instanceof ApiError && e.status === 409 ? e.message : e instanceof Error ? e.message : "Something went wrong");
    } finally {
      setBusy(null);
    }
  };
  const chooseAnother = () => {
    setTarget(null);
    if (ranking) setRankOpen(true);
  };

  const employees = (meta.data?.employees ?? []).filter((e) => e.id !== m.employee.id);
  return (
    <Card style={{ gap: space.md }} testID="dispatch-card">
      <SectionTitle>{m.unassigned ? "Assign this visit" : "Reassign"}</SectionTitle>
      {m.urgent?.status === "declined" ? <Banner tone="warning" message={`Declined: ${m.urgent.reason}`} testID="dispatch-declined-reason" /> : null}
      {m.urgent?.status === "pending" ? <T color="warning" testID="dispatch-pending">Waiting for {m.employee.name} to accept</T> : null}
      {m.urgent?.status === "accepted" ? <T color="success" testID="dispatch-accepted">Accepted by {m.employee.name}</T> : null}
      {urgent ? <Button label="Find best employee" icon="crosshair" onPress={find} testID="dispatch-find-best-button" /> : null}
      <SelectField label="Assign to…" placeholder="Choose an employee" options={employees.map((e) => ({ value: e.id, label: e.name }))} value={pick ? [pick] : []} onChange={(v) => setPick(v[0] ?? "")} testID="dispatch-assign-select" />
      <Button label={m.unassigned ? "Review and assign" : "Review and reassign"} variant="outline" disabled={!pick} onPress={() => openPreview(pick, employees.find((e) => e.id === pick)?.name ?? "", null)} testID="dispatch-assign-review-button" />

      <Sheet visible={rankOpen} onClose={() => setRankOpen(false)} title="Best employees" testID="dispatch-candidates-sheet">
        <ScrollView contentContainerStyle={{ gap: space.md }}>
          {error ? <Banner message={error} testID="dispatch-error" /> : null}
          {!ranking && !error ? (<><Skeleton height={96} /><Skeleton height={96} /></>) : null}
          {ranking?.message ? <Banner tone="warning" message={ranking.message} testID="dispatch-no-candidates" /> : null}
          {ranking?.ai_note ? <T variant="caption" color="muted" testID="dispatch-ai-note">{ranking.ai_note}</T> : null}
          {ranking?.candidates.map((c) => (
            <View key={c.employee.id} testID={`dispatch-candidate-${c.rank}`} style={{ padding: space.md, gap: 4, borderRadius: radius.lg, borderWidth: 1, borderColor: c.conflicts.length ? colors.error : colors.border, backgroundColor: colors.surfaceSecondary }}>
              <T variant="bodyStrong">{c.rank}. {c.employee.name}{c.assigned_employee ? " · Customer's employee" : ""}</T>
              {c.eta_min != null ? <T color="onSurface" testID={`dispatch-candidate-eta-${c.rank}`}>{c.eta_min} min by road · {c.km} km straight line</T> : <T color="onSurfaceSecondary" testID={`dispatch-candidate-distance-${c.rank}`}>{c.distance_label}</T>}
              <T variant="caption" color={c.location_stale ? "warning" : "muted"} testID={`dispatch-candidate-age-${c.rank}`}>Location {c.location_age_min} min old{c.location_stale ? " · stale" : ""}</T>
              <T variant="caption" color="onSurfaceSecondary">{c.status} · {c.remaining_stops} {c.remaining_stops === 1 ? "stop" : "stops"} left today</T>
              {c.conflicts.map((x, i) => (<T key={i} variant="caption" color="error">{x}</T>))}
              <T variant="caption" color="onSurfaceSecondary" testID={`dispatch-candidate-reason-${c.rank}`}>{c.reason}</T>
              <Button label="Assign" compact onPress={() => openPreview(c.employee.id, c.employee.name, ranking.dispatch_id)} testID={`dispatch-candidate-assign-${c.rank}`} />
            </View>
          ))}
          {ranking?.route_error ? <T variant="caption" color="muted">{ranking.route_error}</T> : null}
        </ScrollView>
      </Sheet>

      <Sheet visible={!!target} onClose={() => setTarget(null)} title={`Assign to ${lastName}`} testID="dispatch-preview-sheet">
        <ScrollView contentContainerStyle={{ gap: space.md }}>
          {error ? <Banner message={error} testID="dispatch-assign-error" /> : null}
          {!preview && !error ? <Skeleton height={160} /> : null}
          {preview ? <Comparison p={preview} /> : null}
          {preview && preview.conflicts.length ? (
            <View style={{ gap: space.sm }}>
              <Button label="Assign anyway" variant="danger" loading={busy === "anyway"} onPress={() => assign(true)} testID="dispatch-assign-anyway" />
              <Button label="Choose another employee" variant="outline" onPress={chooseAnother} testID="dispatch-choose-another" />
              <Button label="Cancel" variant="ghost" onPress={() => setTarget(null)} testID="dispatch-cancel" />
            </View>
          ) : preview ? (
            <View style={{ gap: space.sm }}>
              <Button label={`Assign to ${lastName}`} icon="check" loading={busy === "assign"} onPress={() => assign(false)} testID="dispatch-assign-confirm" />
              <Button label="Cancel" variant="ghost" onPress={() => setTarget(null)} testID="dispatch-cancel" />
            </View>
          ) : null}
        </ScrollView>
      </Sheet>
    </Card>
  );
}
