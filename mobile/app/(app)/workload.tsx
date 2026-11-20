import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { RefreshControl, ScrollView, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { api } from "@/src/api";
import { useTheme } from "@/src/theme";
import { useToast } from "@/src/toast";
import { Banner, Button, Card, EmptyState, Icon, ScreenHeader, Sheet, Skeleton, space, T } from "@/src/ui";

type Rec = { id: string; line: string; from: { id: string; name: string; visits: number }; to: { id: string; name: string; visits: number }; moves: { meeting_id: string; customer: string; start_time: string }[] };
type Change = { meeting_id: string; customer: string; time: string; from: string; to: string; allowed: boolean; reason: string | null };

export default function Workload() {
  const { colors } = useTheme();
  const insets = useSafeAreaInsets();
  const toast = useToast();
  const q = useQuery({ queryKey: ["workload"], queryFn: () => api<{ date: string; items: Rec[]; message: string | null }>("/workload?date=tomorrow") });
  const [rec, setRec] = useState<Rec | null>(null);
  const [changes, setChanges] = useState<Change[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const moves = (r: Rec) => r.moves.map((m) => ({ meeting_id: m.meeting_id, to_employee_id: r.to.id }));
  const preview = async (r: Rec) => {
    setErr(null);
    setRec(r);
    setChanges((await api<{ changes: Change[] }>("/workload/apply", { method: "POST", body: { moves: moves(r) } })).changes);
  };
  const confirm = async () => {
    if (!rec) return;
    setBusy(true);
    try {
      const r = await api<{ message: string }>("/workload/apply", { method: "POST", body: { moves: moves(rec), confirm: true } });
      toast(r.message);
      setRec(null);
      q.refetch();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Could not apply");
    } finally {
      setBusy(false);
    }
  };
  return (
    <View style={{ flex: 1, backgroundColor: colors.surface }} testID="workload-screen">
      <ScreenHeader title="Balance workload" subtitle={q.data ? `Tomorrow · ${q.data.date}` : undefined} back />
      <ScrollView contentContainerStyle={{ padding: space.lg, gap: space.md, paddingBottom: insets.bottom + space.xxxl * 2 }} refreshControl={<RefreshControl refreshing={q.isRefetching} onRefresh={() => { q.refetch(); }} tintColor={colors.brandPrimary} />}>
        {q.isLoading ? <Skeleton height={120} /> : null}
        {q.data && !q.data.items.length ? <EmptyState icon="sliders" title={q.data.message ?? "Workload looks balanced"} testID="workload-empty" /> : null}
        {(q.data?.items ?? []).map((r) => (
          <Card key={r.id} style={{ gap: space.sm }} testID={`workload-rec-${r.id}`}>
            <View style={{ flexDirection: "row", gap: space.sm, alignItems: "center" }}>
              <Icon name="shuffle" size={16} color="brandPrimary" />
              <T variant="label" color="muted">RECOMMENDATION</T>
            </View>
            <T variant="bodyStrong" testID={`workload-line-${r.id}`}>{r.line}</T>
            <T variant="caption" color="muted">{r.moves.map((m) => `${m.start_time} ${m.customer}`).join(" · ")}</T>
            <Button label="Review changes" compact onPress={() => preview(r)} testID={`workload-review-${r.id}`} />
          </Card>
        ))}
        <T variant="caption" color="muted">Fixed meetings are never moved. Nothing changes until you confirm.</T>
      </ScrollView>
      <Sheet visible={!!rec} onClose={() => setRec(null)} title="Confirm reassignments" testID="workload-confirm-sheet">
        <View style={{ gap: space.md }}>
          {err ? <Banner message={err} testID="workload-error" /> : null}
          {(changes ?? []).map((c) => (
            <View key={c.meeting_id} style={{ borderBottomWidth: 1, borderBottomColor: colors.divider, paddingBottom: space.sm }}>
              <T variant="bodyStrong">{c.time} · {c.customer}</T>
              <T color={c.allowed ? "onSurfaceSecondary" : "error"}>{c.allowed ? `${c.from} → ${c.to}` : c.reason}</T>
            </View>
          ))}
          <Button label="Confirm and reassign" icon="check" loading={busy} onPress={confirm} testID="workload-confirm-button" />
        </View>
      </Sheet>
    </View>
  );
}
