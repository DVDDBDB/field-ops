import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { RefreshControl, ScrollView, View } from "react-native";
import { KeyboardAwareScrollView } from "react-native-keyboard-controller";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { api } from "@/src/api";
import { DateField, useCompanyNow } from "@/src/pickers";
import { useTheme } from "@/src/theme";
import { useToast } from "@/src/toast";
import { Badge, Banner, Button, Card, Chip, EmptyState, Input, ScreenHeader, SectionTitle, Sheet, Skeleton, space, T } from "@/src/ui";

type Bal = { key: string; name: string; quota: number | null; used: number; pending: number; remaining: number | null };
type Req = { id: string; label: string; days: number; status: string; comment?: string; from: string };
const TONE: Record<string, "warning" | "success" | "error" | "neutral"> = { pending: "warning", approved: "success", rejected: "error", cancelled: "neutral" };

function ApplySheet({ visible, onClose, onDone, types }: { visible: boolean; onClose: () => void; onDone: () => void; types: Bal[] }) {
  const now = useCompanyNow();
  const [f, setF] = useState({ type_key: "casual", from_date: "", to_date: "", half: "" as "" | "first" | "second", reason: "" });
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const go = async () => {
    setBusy(true);
    setErr(null);
    try {
      const to = f.half ? f.from_date : f.to_date || f.from_date;
      await api("/leave", { method: "POST", body: { type_key: f.type_key, from_date: f.from_date, to_date: to, half_day: f.half || null, reason: f.reason } });
      onDone();
      onClose();
      setF({ ...f, from_date: "", to_date: "", half: "", reason: "" });
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  };
  return (
    <Sheet visible={visible} onClose={onClose} title="Apply for leave" testID="leave-apply-sheet">
      <KeyboardAwareScrollView bottomOffset={24} keyboardShouldPersistTaps="handled" contentContainerStyle={{ gap: space.md }}>
        {err ? <Banner message={err} testID="leave-apply-error" /> : null}
        <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: space.sm }}>
          {types.map((t) => (
            <Chip key={t.key} label={t.remaining == null ? t.name : `${t.name} · ${t.remaining}`} selected={f.type_key === t.key} onPress={() => setF({ ...f, type_key: t.key })} testID={`leave-type-${t.key}`} />
          ))}
        </ScrollView>
        <View style={{ flexDirection: "row", gap: space.sm }}>
          <View style={{ flex: 1 }}>
            <DateField label="From" value={f.from_date} onChange={(v) => setF({ ...f, from_date: v })} minDate={now.today || undefined} placeholder="Pick" testID="leave-from-input" />
          </View>
          {!f.half ? (
            <View style={{ flex: 1 }}>
              <DateField label="To" value={f.to_date} onChange={(v) => setF({ ...f, to_date: v })} minDate={f.from_date || now.today || undefined} placeholder="Same" testID="leave-to-input" />
            </View>
          ) : null}
        </View>
        <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: space.sm }}>
          {(
            [
              ["", "Full day(s)"],
              ["first", "First half"],
              ["second", "Second half"],
            ] as const
          ).map(([k, l]) => (
            <Chip key={k || "full"} label={l} selected={f.half === k} onPress={() => setF({ ...f, half: k })} testID={`leave-half-${k || "full"}`} />
          ))}
        </ScrollView>
        <Input label="Reason" value={f.reason} onChangeText={(v) => setF({ ...f, reason: v })} testID="leave-reason-input" />
        <Button label="Submit request" icon="send" loading={busy} disabled={!f.from_date} onPress={go} testID="leave-submit-button" />
      </KeyboardAwareScrollView>
    </Sheet>
  );
}

export default function LeaveScreen() {
  const { colors } = useTheme();
  const insets = useSafeAreaInsets();
  const toast = useToast();
  const now = useCompanyNow();
  const [apply, setApply] = useState(false);
  const bal = useQuery({ queryKey: ["leave-bal"], queryFn: () => api<{ year: number; items: Bal[] }>("/leave/balances") });
  const reqs = useQuery({ queryKey: ["leave-mine"], queryFn: () => api<{ items: Req[] }>("/leave?mine=true") });
  const refresh = () => {
    bal.refetch();
    reqs.refetch();
  };
  const [arm, setArm] = useState<string | null>(null);
  const cancel = async (id: string) => {
    if (arm !== id) {
      setArm(id);
      toast("Tap again to cancel this leave");
      return;
    }
    setArm(null);
    try {
      await api(`/leave/${id}/cancel`, { method: "POST" });
      toast("Leave cancelled");
      refresh();
    } catch (e) {
      toast(e instanceof Error ? e.message : "Could not cancel");
    }
  };
  return (
    <View style={{ flex: 1, backgroundColor: colors.surface }} testID="leave-screen">
      <ScreenHeader title="Leave" subtitle={bal.data ? `Balances for ${bal.data.year}` : undefined} back right={<Button label="Apply" icon="plus" compact onPress={() => setApply(true)} testID="leave-apply-button" />} />
      <ScrollView contentContainerStyle={{ padding: space.lg, gap: space.lg, paddingBottom: insets.bottom + space.xxxl * 2 }} refreshControl={<RefreshControl refreshing={bal.isRefetching} onRefresh={refresh} tintColor={colors.brandPrimary} />}>
        {bal.isLoading ? <Skeleton height={96} /> : null}
        <View style={{ flexDirection: "row", flexWrap: "wrap", gap: space.sm }} testID="leave-balances">
          {(bal.data?.items ?? []).map((b) => (
            <Card key={b.key} style={{ width: "48%", gap: 2 }} testID={`leave-balance-${b.key}`}>
              <T variant="caption" color="muted">{b.name}</T>
              <T variant="metric">{b.remaining == null ? "—" : b.remaining}</T>
              <T variant="caption" color="muted">{b.quota == null ? `${b.used} used · no quota` : `of ${b.quota} · ${b.used} used${b.pending ? ` · ${b.pending} pending` : ""}`}</T>
            </Card>
          ))}
        </View>
        <View>
          <SectionTitle>My requests</SectionTitle>
          {reqs.data?.items.length === 0 ? <EmptyState icon="calendar" title="No leave requests" body="Tap Apply to request leave." testID="leave-empty" /> : null}
          <View style={{ gap: space.sm }}>
            {(reqs.data?.items ?? []).map((r) => (
              <Card key={r.id} style={{ gap: space.xs }} testID={`leave-row-${r.id}`}>
                <View style={{ flexDirection: "row", alignItems: "center", gap: space.sm }}>
                  <T variant="bodyStrong" style={{ flex: 1 }}>{r.label}</T>
                  <Badge label={r.status[0].toUpperCase() + r.status.slice(1)} tone={TONE[r.status]} testID={`leave-status-${r.id}`} />
                </View>
                <T variant="caption" color="muted">{r.days} day{r.days === 1 ? "" : "s"}{r.comment ? ` · “${r.comment}”` : ""}</T>
                {r.status === "pending" || (r.status === "approved" && !!now.today && r.from > now.today) ? (
                  <Button label={arm === r.id ? "Tap again to confirm" : "Cancel request"} variant={arm === r.id ? "danger" : "ghost"} compact onPress={() => cancel(r.id)} testID={`leave-cancel-${r.id}`} />
                ) : null}
              </Card>
            ))}
          </View>
        </View>
      </ScrollView>
      <ApplySheet visible={apply} onClose={() => setApply(false)} onDone={() => { toast("Leave request sent"); refresh(); }} types={bal.data?.items ?? []} />
    </View>
  );
}
