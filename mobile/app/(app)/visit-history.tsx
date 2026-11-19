import { useQuery } from "@tanstack/react-query";
import { useLocalSearchParams, useRouter } from "expo-router";
import { useState } from "react";
import { FlatList, Pressable, RefreshControl, ScrollView, View } from "react-native";

import { api } from "@/src/api";
import { DateField } from "@/src/pickers";
import { useSession } from "@/src/auth";
import { useTheme } from "@/src/theme";
import { Button, Chip, EmptyState, ErrorState, radius, ScreenHeader, Skeleton, space, T } from "@/src/ui";
import { Pill } from "@/src/visits/components";
import { addDays, Meeting, statusColor } from "@/src/visits/types";

export default function VisitHistory() {
  const { user: uid } = useLocalSearchParams<{ user?: string }>();
  const router = useRouter();
  const { user } = useSession();
  const { colors } = useTheme();
  const today = useQuery({ queryKey: ["meetings-today"], queryFn: () => api<{ today: string }>(`/meetings?status=none`) });
  const [range, setRange] = useState<"7" | "30" | "all" | "custom">("7");
  const [custom, setCustom] = useState({ from: "", to: "" });
  const [applied, setApplied] = useState({ from: "", to: "" });
  const t = today.data?.today;
  const span = range === "custom" ? applied : range === "all" || !t ? { from: "", to: "" } : { from: addDays(t, -(Number(range) - 1)), to: t };
  const who = uid ?? user.id;
  const q = useQuery({
    queryKey: ["visit-history", who, span.from, span.to],
    enabled: range === "all" || !!t,
    queryFn: () => api<{ employee: { name: string }; items: Meeting[] }>(`/visits/history?employee=${who}${span.from ? `&from=${span.from}` : ""}${span.to ? `&to=${span.to}` : ""}`),
  });

  return (
    <View style={{ flex: 1, backgroundColor: colors.surface }} testID="visit-history-screen">
      <ScreenHeader title="Visit history" subtitle={q.data?.employee.name} back />
      <View style={{ height: 56 }}>
        <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: space.sm, paddingHorizontal: space.lg, alignItems: "center" }}>
          <Chip label="7 days" selected={range === "7"} onPress={() => setRange("7")} testID="visit-history-range-7" />
          <Chip label="30 days" selected={range === "30"} onPress={() => setRange("30")} testID="visit-history-range-30" />
          <Chip label="All" selected={range === "all"} onPress={() => setRange("all")} testID="visit-history-range-all" />
          <Chip label="Custom" selected={range === "custom"} onPress={() => setRange("custom")} testID="visit-history-range-custom" />
        </ScrollView>
      </View>
      {range === "custom" ? (
        <View style={{ gap: space.sm, paddingHorizontal: space.lg }}>
          <View>
            <DateField label="From" value={custom.from} onChange={(v) => setCustom({ ...custom, from: v })} testID="visit-history-from-input" />
          </View>
          <View>
            <DateField label="To" value={custom.to} onChange={(v) => setCustom({ ...custom, to: v })} testID="visit-history-to-input" />
          </View>
          <Button label="Apply range" onPress={() => setApplied(custom)} testID="visit-history-apply-button" />
        </View>
      ) : null}
      <T variant="caption" color="muted" style={{ paddingHorizontal: space.lg, paddingVertical: space.sm, borderBottomWidth: 1, borderBottomColor: colors.divider }} testID="visit-history-count">
        {q.data ? `${q.data.items.length} visits${span.from ? ` · ${span.from} to ${span.to || "today"}` : ""}` : " "}
      </T>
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
          keyExtractor={(m) => m.id}
          contentContainerStyle={{ padding: space.lg, gap: space.sm, paddingBottom: space.xl }}
          refreshControl={<RefreshControl refreshing={q.isRefetching} onRefresh={() => { q.refetch(); }} tintColor={colors.brandPrimary} />}
          ListEmptyComponent={<EmptyState icon="clock" title="No visits in this range" testID="visit-history-empty" />}
          renderItem={({ item }) => (
            <Pressable onPress={() => router.push(`/meeting/${item.id}`)} testID={`visit-history-row-${item.id}`} style={({ pressed }) => ({ padding: space.md, gap: 4, borderRadius: radius.lg, backgroundColor: colors.surfaceSecondary, borderWidth: 1, borderColor: colors.border, opacity: pressed ? 0.75 : 1 })}>
              <View style={{ flexDirection: "row", alignItems: "center", gap: space.sm }}>
                <T variant="bodyStrong" style={{ flex: 1 }} numberOfLines={1}>
                  {item.customer.name}
                </T>
                <Pill label={item.status_label} color={statusColor(colors, item.status)} testID={`visit-history-status-${item.id}`} />
              </View>
              <T variant="caption" color="muted" testID={`visit-history-meta-${item.id}`}>
                {item.date} · {item.start_time} · {item.time_on_site_label ? `${item.time_on_site_label} on site` : "No time on site"}
                {item.report ? ` · ${item.report.outcome_label}` : ""}
              </T>
            </Pressable>
          )}
        />
      )}
    </View>
  );
}
