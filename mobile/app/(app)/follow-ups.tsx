import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "expo-router";
import { useState } from "react";
import { FlatList, Pressable, RefreshControl, ScrollView, View } from "react-native";

import { api } from "@/src/api";
import { useSession } from "@/src/auth";
import { useTheme } from "@/src/theme";
import { useToast } from "@/src/toast";
import { Badge, Chip, EmptyState, ErrorState, Icon, IconButton, radius, ScreenHeader, Sheet, Skeleton, space, T } from "@/src/ui";
import { FollowUp } from "@/src/visits/types";

const STATUSES: { key: FollowUp["status"]; label: string }[] = [
  { key: "open", label: "Open" },
  { key: "in_progress", label: "In progress" },
  { key: "done", label: "Done" },
  { key: "cancelled", label: "Cancelled" },
];

export default function FollowUps() {
  const router = useRouter();
  const qc = useQueryClient();
  const toast = useToast();
  const { capabilities } = useSession();
  const { colors } = useTheme();
  const [scope, setScope] = useState<"my" | "team">("my");
  const [editing, setEditing] = useState<FollowUp | null>(null);
  const q = useQuery({ queryKey: ["follow-ups", scope], queryFn: () => api<{ overdue_count: number; open_count: number; items: FollowUp[] }>(`/follow-ups?scope=${scope}`) });

  const setStatus = async (status: FollowUp["status"]) => {
    if (!editing) return;
    try {
      await api(`/follow-ups/${editing.id}`, { method: "PATCH", body: { status } });
      setEditing(null);
      qc.invalidateQueries({ queryKey: ["follow-ups"] });
      toast("Follow-up updated");
    } catch (e) {
      toast(e instanceof Error ? e.message : "Something went wrong", "error");
    }
  };

  return (
    <View style={{ flex: 1, backgroundColor: colors.surface }} testID="follow-ups-screen">
      <ScreenHeader title={scope === "my" ? "My follow-ups" : "Team follow-ups"} back right={<IconButton icon="plus" label="Add follow-up" onPress={() => router.push("/follow-up-form")} testID="follow-ups-add-button" />} />
      <View style={{ height: 56, borderBottomWidth: 1, borderBottomColor: colors.divider }}>
        <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: space.sm, paddingHorizontal: space.lg, alignItems: "center" }}>
          <Chip label="My follow-ups" selected={scope === "my"} onPress={() => setScope("my")} testID="follow-ups-scope-my" />
          {capabilities.view_people ? <Chip label="Team follow-ups" selected={scope === "team"} onPress={() => setScope("team")} testID="follow-ups-scope-team" /> : null}
        </ScrollView>
      </View>
      {q.data ? (
        <View style={{ flexDirection: "row", gap: space.md, padding: space.lg, paddingBottom: 0 }}>
          <View style={{ flex: 1, padding: space.md, borderRadius: radius.md, backgroundColor: q.data.overdue_count ? colors.errorSoft : colors.surfaceSecondary, borderWidth: 1, borderColor: q.data.overdue_count ? colors.error : colors.border }} testID="follow-ups-overdue-card">
            <T variant="metric" color={q.data.overdue_count ? "error" : "onSurface"} testID="follow-ups-overdue-count">
              {q.data.overdue_count}
            </T>
            <T variant="caption" color={q.data.overdue_count ? "error" : "muted"}>Overdue</T>
          </View>
          <View style={{ flex: 1, padding: space.md, borderRadius: radius.md, backgroundColor: colors.surfaceSecondary, borderWidth: 1, borderColor: colors.border }}>
            <T variant="metric" testID="follow-ups-open-count">{q.data.open_count}</T>
            <T variant="caption" color="muted">Open</T>
          </View>
        </View>
      ) : null}
      {q.isLoading ? (
        <View style={{ padding: space.lg, gap: space.sm }}>
          <Skeleton />
          <Skeleton />
        </View>
      ) : q.error ? (
        <ErrorState message={(q.error as Error).message} onRetry={() => q.refetch()} />
      ) : (
        <FlatList
          data={q.data?.items ?? []}
          keyExtractor={(f) => f.id}
          contentContainerStyle={{ padding: space.lg, gap: space.sm, paddingBottom: space.xl }}
          refreshControl={<RefreshControl refreshing={q.isRefetching} onRefresh={() => { q.refetch(); }} tintColor={colors.brandPrimary} />}
          ListEmptyComponent={<EmptyState icon="check-square" title="No follow-ups" body="Follow-ups from visit reports appear here." testID="follow-ups-empty" />}
          renderItem={({ item }) => (
            <Pressable
              onPress={() => setEditing(item)}
              testID={`follow-up-row-${item.id}`}
              style={({ pressed }) => ({ padding: space.md, gap: 4, borderRadius: radius.lg, borderWidth: 1, borderColor: item.overdue ? colors.error : colors.border, backgroundColor: item.overdue ? colors.errorSoft : colors.surfaceSecondary, opacity: pressed ? 0.75 : 1 })}
            >
              <View style={{ flexDirection: "row", alignItems: "center", gap: space.sm }}>
                {item.overdue ? <Icon name="alert-circle" size={16} color="error" /> : null}
                <T variant="bodyStrong" color={item.overdue ? "error" : "onSurface"} style={{ flex: 1 }} numberOfLines={1} testID={`follow-up-customer-${item.id}`}>
                  {item.customer.name}
                </T>
                <Badge label={item.overdue ? "Overdue" : item.status_label} tone={item.overdue ? "error" : item.status === "done" ? "success" : item.status === "cancelled" ? "neutral" : "brand"} testID={`follow-up-status-${item.id}`} />
              </View>
              <T variant="caption" color={item.overdue ? "error" : "muted"}>
                Due {item.date} {item.time} · {item.responsible.name}
                {item.overdue ? ` · ${item.status_label}` : ""}
              </T>
              {item.remarks ? <T color="onSurfaceSecondary">{item.remarks}</T> : null}
            </Pressable>
          )}
        />
      )}
      <Sheet visible={!!editing} onClose={() => setEditing(null)} title={editing ? `${editing.customer.name} · ${editing.date} ${editing.time}` : ""} testID="follow-up-status-sheet">
        <View style={{ gap: space.sm }}>
          {STATUSES.map((s) => (
            <Pressable key={s.key} onPress={() => setStatus(s.key)} testID={`follow-up-set-status-${s.key}`} style={({ pressed }) => ({ minHeight: 52, justifyContent: "center", paddingHorizontal: space.md, borderRadius: radius.md, backgroundColor: editing?.status === s.key ? colors.brandTertiary : pressed ? colors.surfaceTertiary : "transparent" })}>
              <T variant="bodyStrong">{s.label}</T>
            </Pressable>
          ))}
          {editing?.meeting_id ? (
            <Pressable onPress={() => { const mid = editing.meeting_id; setEditing(null); router.push(`/meeting/${mid}`); }} testID="follow-up-open-meeting" style={{ minHeight: 48, justifyContent: "center", paddingHorizontal: space.md }}>
              <T color="brandPrimary" variant="bodyStrong">Open linked meeting</T>
            </Pressable>
          ) : null}
        </View>
      </Sheet>
    </View>
  );
}
