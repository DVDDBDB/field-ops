/** Phase 7 manager + employee cards: Needs attention (REQ-310..314) and performance (REQ-323). */
import { useQuery } from "@tanstack/react-query";
import { useRouter } from "expo-router";
import { useState } from "react";
import { ActivityIndicator, View } from "react-native";

import { api } from "@/src/api";
import { useSession } from "@/src/auth";
import { useTheme } from "@/src/theme";
import { useToast } from "@/src/toast";
import { Badge, Button, Card, Icon, SectionTitle, space, T } from "@/src/ui";

type Item = {
  id: string;
  type: string;
  title: string;
  line: string;
  ai: boolean;
  employee: { id: string; name: string };
  link: { type: string; id: string; date?: string };
  actions: string[];
};

const TYPE_LABEL: Record<string, string> = {
  escalation: "Escalation",
  delayed: "Delayed visit",
  incomplete_report: "Incomplete report",
  overdue_follow_up: "Missed deadline",
  unproductive: "Unproductive plan",
};

export function NeedsAttention() {
  const router = useRouter();
  const toast = useToast();
  const { company } = useSession();
  const [busy, setBusy] = useState<string | null>(null);
  const enabled = company.ai_features?.assistant !== false;
  const q = useQuery({
    queryKey: ["needs-attention"],
    queryFn: () => api<{ items: Item[]; message: string | null }>("/assistant/needs-attention"),
    enabled,
    refetchInterval: 120000,
  });
  if (!enabled) return null;
  const open = (i: Item) => {
    const l = i.link;
    if (l.type === "meeting") router.push(`/meeting/${l.id}`);
    else if (l.type === "alert") router.push(`/alert/${l.id}`);
    else if (l.type === "plan") router.push(`/plan?employee=${l.id}&date=${l.date ?? "today"}`);
    else router.push("/follow-ups");
  };
  const remind = async (i: Item) => {
    setBusy(i.id);
    try {
      const r = await api<{ message: string }>("/assistant/remind", { method: "POST", body: { employee_id: i.employee.id, item_id: i.id } });
      toast(r.message);
    } catch (e) {
      toast(e instanceof Error ? e.message : "Something went wrong", "error");
    } finally {
      setBusy(null);
    }
  };
  const items = q.data?.items ?? [];
  return (
    <View style={{ gap: space.sm }} testID="needs-attention-panel">
      <SectionTitle>Needs attention</SectionTitle>
      {q.isLoading ? (
        <Card style={{ alignItems: "center" }}>
          <ActivityIndicator testID="needs-attention-loading" />
          <T variant="caption" color="muted">
            Checking your team…
          </T>
        </Card>
      ) : q.error ? (
        <Card>
          <T color="muted" testID="needs-attention-error">
            {(q.error as Error).message}
          </T>
          <Button label="Retry" compact variant="ghost" onPress={() => q.refetch()} testID="needs-attention-retry" />
        </Card>
      ) : !items.length ? (
        <Card>
          <T color="muted" testID="needs-attention-empty">
            {q.data?.message ?? "Nothing needs attention right now"}
          </T>
        </Card>
      ) : (
        items.slice(0, 6).map((i) => (
          <Card key={i.id} style={{ gap: space.xs }} testID={`needs-attention-item-${i.id}`}>
            <View style={{ flexDirection: "row", gap: space.sm, alignItems: "center", flexWrap: "wrap" }}>
              <Badge label={TYPE_LABEL[i.type] ?? i.type} tone={i.type === "escalation" || i.type === "delayed" ? "error" : "warning"} />
              <T variant="caption" color="muted">
                {i.employee.name}
              </T>
            </View>
            <T variant="bodyStrong">{i.title}</T>
            <T color="onSurfaceSecondary" testID={`needs-attention-line-${i.id}`}>
              {i.line}
            </T>
            <View style={{ flexDirection: "row", gap: space.sm, flexWrap: "wrap" }}>
              <Button label="Open" compact variant="secondary" onPress={() => open(i)} testID={`needs-attention-open-${i.id}`} style={{ minHeight: 44 }} />
              {i.actions.includes("reassign") ? (
                <Button label="Reassign" compact variant="ghost" icon="repeat" onPress={() => router.push(`/meeting/${i.link.id}`)} testID={`needs-attention-reassign-${i.id}`} style={{ minHeight: 44 }} />
              ) : null}
              <Button label="Remind employee" compact variant="ghost" icon="bell" loading={busy === i.id} onPress={() => remind(i)} testID={`needs-attention-remind-${i.id}`} style={{ minHeight: 44 }} />
            </View>
          </Card>
        ))
      )}
    </View>
  );
}

type Perf = { title: string; kind: "my" | "team"; planned: number; due: number; completed: number; missed: number; completion_rate: number; km: number; km_per_completed_visit: number | null; avg_site_minutes: number | null; people: number };

function Stat({ label, value, id }: { label: string; value: string | number; id: string }) {
  return (
    <View style={{ flex: 1, minWidth: 90 }}>
      <T variant="metric" testID={`performance-${id}`}>
        {value}
      </T>
      <T variant="caption" color="muted">
        {label}
      </T>
    </View>
  );
}

export function PerformanceCard() {
  const { colors } = useTheme();
  const q = useQuery({ queryKey: ["performance"], queryFn: () => api<Perf>("/analytics/me?range=week") });
  if (!q.data) return null;
  const p = q.data;
  return (
    <Card testID="performance-card" style={{ gap: space.md }}>
      <View style={{ flexDirection: "row", alignItems: "center", gap: space.sm }}>
        <Icon name="trending-up" size={18} color="brandPrimary" />
        <T variant="bodyStrong" style={{ flex: 1 }} testID="performance-title">
          {p.title}
        </T>
        <T variant="caption" color="muted">
          This week{p.kind === "team" ? ` · ${p.people} people` : ""}
        </T>
      </View>
      <View style={{ height: 8, borderRadius: 4, backgroundColor: colors.surfaceTertiary, overflow: "hidden" }}>
        <View style={{ width: `${Math.min(100, p.completion_rate)}%`, height: 8, backgroundColor: colors.brandPrimary }} />
      </View>
      <View style={{ flexDirection: "row", flexWrap: "wrap", gap: space.md }}>
        <Stat label="Completion" value={`${p.completion_rate}%`} id="completion" />
        <Stat label={`of ${p.due} due visits done`} value={p.completed} id="completed" />
        <Stat label="Missed" value={p.missed} id="missed" />
        <Stat label="km (GPS)" value={p.km} id="km" />
        <Stat label="Avg min on site" value={p.avg_site_minutes ?? "—"} id="site-minutes" />
      </View>
    </Card>
  );
}
