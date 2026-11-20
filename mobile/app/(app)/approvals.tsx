import { useQuery } from "@tanstack/react-query";
import { useRouter } from "expo-router";
import { useState } from "react";
import { FlatList, RefreshControl, ScrollView, View } from "react-native";

import { api } from "@/src/api";
import { useTheme } from "@/src/theme";
import { Badge, Button, Card, Chip, EmptyState, ErrorState, ScreenHeader, Skeleton, space, T } from "@/src/ui";
import { DecideSheet, Target } from "@/src/phase8/DecideSheet";
import { inr } from "@/src/phase8/files";

const day = (d: string) => new Date(`${d}T00:00:00`).toLocaleDateString("en-IN", { day: "2-digit", month: "short" });
type Leave = { id: string; employee: { name: string }; label: string; days: number; reason: string };
type Expense = { id: string; employee: { name: string }; type: string; date: string; amount: number; km?: number; rate?: number; over_limit: boolean; limit?: number; notes: string };
type Plan = { id: string; employee_id: string; employee: string; date: string; stops: number };
type Inbox = { plans: Plan[]; leave: Leave[]; expenses: Expense[]; counts: { plans: number; leave: number; expenses: number; total: number } };

export default function Approvals() {
  const { colors } = useTheme();
  const router = useRouter();
  const [tab, setTab] = useState<"leave" | "expenses" | "plans">("leave");
  const [target, setTarget] = useState<Target>(null);
  const q = useQuery({ queryKey: ["approvals"], queryFn: () => api<Inbox>("/approvals") });
  const c = q.data?.counts;
  const tabs = [
    ["leave", `Leave (${c?.leave ?? 0})`],
    ["expenses", `Expenses (${c?.expenses ?? 0})`],
    ["plans", `Plans (${c?.plans ?? 0})`],
  ] as const;
  const data: (Leave | Expense | Plan)[] = q.data ? q.data[tab] : [];
  return (
    <View style={{ flex: 1, backgroundColor: colors.surface }} testID="approvals-screen">
      <ScreenHeader title="Approvals" subtitle={c ? `${c.total} waiting for you` : undefined} back />
      <View style={{ height: 56, borderBottomWidth: 1, borderBottomColor: colors.divider }}>
        <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: space.sm, paddingHorizontal: space.lg, alignItems: "center" }}>
          {tabs.map(([k, l]) => (
            <Chip key={k} label={l} selected={tab === k} onPress={() => setTab(k)} testID={`approvals-tab-${k}`} />
          ))}
        </ScrollView>
      </View>
      {q.isLoading ? (
        <View style={{ padding: space.lg, gap: space.sm }}>
          <Skeleton />
          <Skeleton />
        </View>
      ) : q.error ? (
        <ErrorState message={(q.error as Error).message} onRetry={() => q.refetch()} />
      ) : (
        <FlatList
          data={data}
          keyExtractor={(x) => x.id}
          contentContainerStyle={{ padding: space.lg, gap: space.md, paddingBottom: space.xxxl * 2 }}
          refreshControl={<RefreshControl refreshing={q.isRefetching} onRefresh={() => { q.refetch(); }} tintColor={colors.brandPrimary} />}
          ListEmptyComponent={<EmptyState icon="inbox" title="All caught up" body="Nothing is waiting for your approval here." testID="approvals-empty" />}
          renderItem={({ item }) => {
            if (tab === "plans") {
              const p = item as Plan;
              return (
                <Card style={{ gap: space.sm }} testID={`approval-plan-${p.employee_id}`}>
                  <T variant="bodyStrong">{p.employee}</T>
                  <T color="muted">Plan for {day(p.date)} · {p.stops} stops</T>
                  <Button label="Review plan" variant="outline" compact onPress={() => router.push("/plans-approval")} testID={`approval-plan-review-${p.employee_id}`} />
                </Card>
              );
            }
            const isLeave = tab === "leave";
            const l = item as Leave;
            const e = item as Expense;
            const title = isLeave ? `${l.employee.name} · ${l.label}` : `${e.employee.name} · ${e.type} ${inr(e.amount)}`;
            return (
              <Card style={{ gap: space.sm }} testID={`approval-${tab}-${item.id}`}>
                <View style={{ flexDirection: "row", alignItems: "center", gap: space.sm }}>
                  <T variant="bodyStrong" style={{ flex: 1 }}>{isLeave ? l.employee.name : e.employee.name}</T>
                  {!isLeave && e.over_limit ? <Badge label={`Over policy limit ${inr(e.limit)}`} tone="warning" testID={`approval-over-limit-${item.id}`} /> : null}
                </View>
                {isLeave ? (
                  <>
                    <T>{l.label} · {l.days} day{l.days === 1 ? "" : "s"}</T>
                    {l.reason ? <T color="muted">{l.reason}</T> : null}
                  </>
                ) : (
                  <>
                    <T variant="heading">{inr(e.amount)}</T>
                    <T color="muted">{e.type} · {day(e.date)}{e.km != null ? ` · ${e.km} km × ${inr(e.rate)}/km` : ""}</T>
                  </>
                )}
                <View style={{ flexDirection: "row", gap: space.sm }}>
                  <Button label="Approve" icon="check" compact style={{ flex: 1 }} onPress={() => setTarget({ kind: isLeave ? "leave" : "expense", id: item.id, title, amount: e.amount, decision: "approve" })} testID={`approval-approve-${item.id}`} />
                  <Button label="Reject" variant="danger" compact style={{ flex: 1 }} onPress={() => setTarget({ kind: isLeave ? "leave" : "expense", id: item.id, title, amount: e.amount, decision: "reject" })} testID={`approval-reject-${item.id}`} />
                </View>
              </Card>
            );
          }}
        />
      )}
      <DecideSheet target={target} onClose={() => setTarget(null)} onDone={() => q.refetch()} />
    </View>
  );
}
