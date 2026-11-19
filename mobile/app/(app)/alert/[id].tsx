import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useLocalSearchParams, useRouter } from "expo-router";
import { useState } from "react";
import { View } from "react-native";
import { KeyboardAwareScrollView } from "react-native-keyboard-controller";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { api } from "@/src/api";
import { useSession } from "@/src/auth";
import { useTheme } from "@/src/theme";
import { useToast } from "@/src/toast";
import { Badge, Banner, Button, Card, ErrorState, Input, ScreenHeader, SectionTitle, Skeleton, space, T } from "@/src/ui";

type Act = { by?: { name: string }; note?: string; time?: string; auto?: boolean } | null;
type Alert = {
  id: string;
  user: { id: string; name: string };
  label: string;
  severity: string;
  status: "open" | "acknowledged" | "resolved";
  date: string;
  time: string;
  ref: { type: string; id: string } | null;
  escalation_level: number;
  escalations: { level: number; date: string; time: string; to: { name: string; role: string }[] }[];
  acknowledged: Act;
  resolution: Act;
};

const STATUS: Record<Alert["status"], { label: string; tone: "brand" | "warning" | "success" }> = {
  open: { label: "Open", tone: "brand" },
  acknowledged: { label: "Acknowledged", tone: "warning" },
  resolved: { label: "Resolved", tone: "success" },
};

export default function AlertDetail() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const router = useRouter();
  const { colors } = useTheme();
  const insets = useSafeAreaInsets();
  const { user } = useSession();
  const qc = useQueryClient();
  const toast = useToast();
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const q = useQuery({ queryKey: ["alert", id], queryFn: () => api<Alert>(`/alerts/${id}`) });
  const a = q.data;
  const isManager = user.role !== "field_employee";

  const act = async (kind: "acknowledge" | "resolve") => {
    setBusy(kind);
    setError(null);
    try {
      qc.setQueryData(["alert", id], await api<Alert>(`/alerts/${id}/${kind}`, { method: "POST", body: { note } }));
      qc.invalidateQueries({ queryKey: ["exceptions"] });
      qc.invalidateQueries({ queryKey: ["needs-attention"] });
      setNote("");
      toast(kind === "acknowledge" ? "Alert acknowledged" : "Alert resolved");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong");
    } finally {
      setBusy(null);
    }
  };

  return (
    <View style={{ flex: 1, backgroundColor: colors.surface }} testID="alert-detail-screen">
      <ScreenHeader title="Alert" subtitle={a ? `${a.date} · ${a.time}` : undefined} back />
      {q.isLoading ? (
        <View style={{ padding: space.lg }}>
          <Skeleton height={120} />
        </View>
      ) : q.error || !a ? (
        <ErrorState message={(q.error as Error)?.message ?? "Not found"} onRetry={() => q.refetch()} />
      ) : (
        <KeyboardAwareScrollView bottomOffset={24} keyboardShouldPersistTaps="handled" contentContainerStyle={{ padding: space.lg, gap: space.lg, paddingBottom: insets.bottom + space.xl }}>
          <Card style={{ gap: space.sm }}>
            <View style={{ flexDirection: "row", gap: space.sm, flexWrap: "wrap" }}>
              <Badge label={STATUS[a.status].label} tone={STATUS[a.status].tone} testID="alert-status" />
              <Badge label={a.severity === "high" ? "High" : "Medium"} tone={a.severity === "high" ? "error" : "warning"} />
              {a.escalation_level ? <Badge label={`Escalated · level ${a.escalation_level}`} tone="error" testID="alert-escalation-level" /> : null}
            </View>
            <T variant="heading" testID="alert-label">
              {a.label}
            </T>
            <T color="muted">{a.user.name}</T>
            {a.ref?.type === "meeting" ? <Button label="Open meeting" compact variant="secondary" icon="calendar" onPress={() => router.push(`/meeting/${a.ref!.id}`)} testID="alert-open-meeting" /> : null}
            {a.ref?.type === "follow_up" ? <Button label="Open follow-ups" compact variant="secondary" icon="check-square" onPress={() => router.push("/follow-ups")} testID="alert-open-follow-ups" /> : null}
          </Card>

          <View testID="alert-history">
            <SectionTitle>History</SectionTitle>
            <Card style={{ gap: space.sm }}>
              <T>
                {a.date} {a.time} — Alert raised
              </T>
              {a.escalations.map((e) => (
                <T key={e.level} testID={`alert-escalation-${e.level}`}>
                  {e.date} {e.time} — Escalated (level {e.level}) to {e.to.map((t) => t.name).join(", ") || "no one available"}
                </T>
              ))}
              {a.acknowledged ? (
                <T testID="alert-ack-entry">
                  {a.acknowledged.time} — Acknowledged by {a.acknowledged.by?.name}
                  {a.acknowledged.note ? `: “${a.acknowledged.note}”` : ""}
                </T>
              ) : null}
              {a.resolution ? (
                <T testID="alert-resolution-entry">
                  {a.resolution.time} — {a.resolution.auto ? `Resolved automatically (${a.resolution.note})` : `Resolved by ${a.resolution.by?.name}${a.resolution.note ? `: “${a.resolution.note}”` : ""}`}
                </T>
              ) : null}
            </Card>
          </View>

          {isManager && a.status !== "resolved" ? (
            <View style={{ gap: space.md }} testID="alert-actions">
              {error ? <Banner message={error} testID="alert-action-error" /> : null}
              <Input label="Note (optional)" value={note} onChangeText={setNote} multiline placeholder="e.g. Called Rahul — traffic on the WEH" testID="alert-note-input" />
              <View style={{ flexDirection: "row", gap: space.sm }}>
                {a.status === "open" ? (
                  <Button label="Acknowledge" variant="secondary" icon="eye" loading={busy === "acknowledge"} onPress={() => act("acknowledge")} testID="alert-acknowledge-button" style={{ flex: 1 }} />
                ) : null}
                <Button label="Resolve" icon="check" loading={busy === "resolve"} onPress={() => act("resolve")} testID="alert-resolve-button" style={{ flex: 1 }} />
              </View>
            </View>
          ) : null}
        </KeyboardAwareScrollView>
      )}
    </View>
  );
}
