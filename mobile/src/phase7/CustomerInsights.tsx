/** AI customer insights + next actions on customer detail (REQ-324..326). Actions only run on tap. */
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { ActivityIndicator, View } from "react-native";

import { api } from "@/src/api";
import { useSession } from "@/src/auth";
import { useToast } from "@/src/toast";
import { Badge, Button, Card, SectionTitle, space, T } from "@/src/ui";

type Action = { id: string; type: "follow_up" | "visit"; title: string; reason: string };
type Insights = {
  empty: boolean;
  unavailable?: boolean;
  message?: string | null;
  relationship_status?: string;
  summary?: string;
  requirements?: string[];
  actions?: Action[];
  applied?: string[];
  stale?: boolean;
  generated_at?: string;
};

export function CustomerInsights({ customerId }: { customerId: string }) {
  const { company } = useSession();
  const qc = useQueryClient();
  const toast = useToast();
  const [busy, setBusy] = useState<string | null>(null);
  const enabled = company.ai_features?.customer_insights !== false;
  const key = ["customer-insights", customerId];
  const q = useQuery({ queryKey: key, queryFn: () => api<Insights>(`/customers/${customerId}/insights`), enabled });
  if (!enabled) return null;
  const refresh = async () => {
    setBusy("refresh");
    try {
      qc.setQueryData(key, await api<Insights>(`/customers/${customerId}/insights/refresh`, { method: "POST" }));
    } catch (e) {
      toast(e instanceof Error ? e.message : "Something went wrong", "error");
    } finally {
      setBusy(null);
    }
  };
  const apply = async (a: Action) => {
    setBusy(a.id);
    try {
      const r = await api<{ message: string }>(`/customers/${customerId}/insights/actions/${a.id}/apply`, { method: "POST", body: {} });
      toast(`${r.message} for tomorrow`);
      qc.setQueryData<Insights>(key, (old) => old && { ...old, applied: [...(old.applied ?? []), a.id] });
      qc.invalidateQueries({ queryKey: ["customer", customerId] });
    } catch (e) {
      toast(e instanceof Error ? e.message : "Something went wrong", "error");
    } finally {
      setBusy(null);
    }
  };
  const d = q.data;
  return (
    <View testID="customer-insights-section">
      <SectionTitle
        right={d && !d.empty ? <Button label="Refresh" compact variant="ghost" icon="refresh-cw" loading={busy === "refresh"} onPress={refresh} testID="customer-insights-refresh-button" /> : undefined}
      >
        AI insights
      </SectionTitle>
      <Card style={{ gap: space.sm }}>
        {q.isLoading ? (
          <View style={{ alignItems: "center", gap: space.xs }}>
            <ActivityIndicator testID="customer-insights-loading" />
            <T variant="caption" color="muted">
              Reading visit history…
            </T>
          </View>
        ) : q.error ? (
          <T color="muted" testID="customer-insights-error">
            {(q.error as Error).message}
          </T>
        ) : !d || d.empty || d.unavailable ? (
          <T color="muted" testID="customer-insights-empty">
            {d?.message ?? "Not enough history for insights yet"}
          </T>
        ) : (
          <>
            <View style={{ flexDirection: "row", gap: space.sm, alignItems: "center", flexWrap: "wrap" }}>
              <Badge label={d.relationship_status || "Status"} tone={d.relationship_status === "At risk" ? "error" : d.relationship_status === "Strong" ? "success" : "brand"} testID="customer-insights-status" />
              {d.stale ? <Badge label="New visits since — refresh" tone="warning" /> : null}
            </View>
            <T color="onSurfaceSecondary" testID="customer-insights-summary">
              {d.summary}
            </T>
            {d.requirements?.length ? (
              <View style={{ gap: 2 }}>
                <T variant="caption" color="muted">
                  Key requirements
                </T>
                {d.requirements.map((r, i) => (
                  <T key={i} testID={`customer-insights-requirement-${i}`}>
                    • {r}
                  </T>
                ))}
              </View>
            ) : null}
            {(d.actions ?? []).map((a) => {
              const done = d.applied?.includes(a.id);
              return (
                <View key={a.id} style={{ gap: space.xs, paddingTop: space.sm }} testID={`customer-insights-action-${a.id}`}>
                  <T variant="bodyStrong">{a.title}</T>
                  <T variant="caption" color="muted">
                    {a.reason}
                  </T>
                  <Button
                    label={done ? "Added" : a.type === "visit" ? "Schedule visit" : "Create follow-up"}
                    icon={done ? "check" : a.type === "visit" ? "calendar" : "check-square"}
                    compact
                    variant="secondary"
                    disabled={done}
                    loading={busy === a.id}
                    onPress={() => apply(a)}
                    testID={`customer-insights-apply-${a.id}`}
                  />
                </View>
              );
            })}
            <T variant="caption" color="muted">
              AI suggestions — nothing is created until you tap.
            </T>
          </>
        )}
      </Card>
    </View>
  );
}
