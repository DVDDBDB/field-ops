import { useQuery } from "@tanstack/react-query";
import { useRouter } from "expo-router";
import { useState } from "react";
import { FlatList, Pressable, RefreshControl, ScrollView, View } from "react-native";

import { api } from "@/src/api";
import { useTheme } from "@/src/theme";
import { Badge, Chip, EmptyState, ErrorState, Icon, ScreenHeader, Skeleton, space, T } from "@/src/ui";

type Summary = { id: string; kind: string; kind_label: string; title: string; headline: string; date: string; time: string };
const KINDS = [
  ["", "All"],
  ["daily", "My day"],
  ["team", "Team"],
  ["briefing", "AI briefing"],
  ["weekly", "Weekly"],
] as const;

export default function Summaries() {
  const router = useRouter();
  const { colors } = useTheme();
  const [kind, setKind] = useState("");
  const q = useQuery({ queryKey: ["summaries", kind], queryFn: () => api<{ items: Summary[] }>(`/summaries${kind ? `?kind=${kind}` : ""}`) });
  return (
    <View style={{ flex: 1, backgroundColor: colors.surface }} testID="summaries-screen">
      <ScreenHeader title="Summaries" subtitle="Daily, team and weekly reports" back />
      <View style={{ height: 56, borderBottomWidth: 1, borderBottomColor: colors.divider }}>
        <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: space.sm, paddingHorizontal: space.lg, alignItems: "center" }}>
          {KINDS.map(([k, label]) => (
            <Chip key={k || "all"} label={label} selected={kind === k} onPress={() => setKind(k)} testID={`summaries-filter-${k || "all"}`} />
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
          data={q.data?.items ?? []}
          keyExtractor={(s) => s.id}
          contentContainerStyle={{ padding: space.lg, gap: space.sm }}
          refreshControl={<RefreshControl refreshing={q.isRefetching} onRefresh={() => { q.refetch(); }} tintColor={colors.brandPrimary} />}
          ListEmptyComponent={<EmptyState icon="file-text" title="No summaries yet" body="Your end-of-day and weekly summaries will appear here." testID="summaries-empty" />}
          renderItem={({ item }) => (
            <Pressable
              onPress={() => router.push(`/summary/${item.id}`)}
              testID={`summary-row-${item.id}`}
              style={({ pressed }) => ({ padding: space.md, borderRadius: 12, backgroundColor: colors.surfaceSecondary, borderWidth: 1, borderColor: colors.border, gap: space.xs, opacity: pressed ? 0.7 : 1 })}
            >
              <View style={{ flexDirection: "row", alignItems: "center", gap: space.sm }}>
                <Badge label={item.kind_label} tone={item.kind === "briefing" || item.kind === "weekly" ? "brand" : "neutral"} />
                <T variant="caption" color="muted" style={{ flex: 1 }}>
                  {item.date} · {item.time}
                </T>
                <Icon name="chevron-right" size={16} color="muted" />
              </View>
              <T variant="bodyStrong">{item.title}</T>
              <T color="onSurfaceSecondary">{item.headline}</T>
            </Pressable>
          )}
        />
      )}
    </View>
  );
}
