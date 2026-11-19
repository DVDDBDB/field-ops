import { useQuery } from "@tanstack/react-query";
import { useRouter } from "expo-router";
import { useState } from "react";
import { FlatList, RefreshControl, ScrollView, View } from "react-native";

import { api } from "@/src/api";
import { useTheme } from "@/src/theme";
import { Badge, Button, Chip, EmptyState, ErrorState, ScreenHeader, Skeleton, space, T } from "@/src/ui";

type Exc = { id: string; user: { id: string; name: string }; type: string; label: string; severity: string; status: string; date: string; time: string; is_alert?: boolean; escalation_level?: number };

export default function Exceptions() {
  const router = useRouter();
  const { colors } = useTheme();
  const [type, setType] = useState("");
  const q = useQuery({
    queryKey: ["exceptions", type],
    queryFn: () => api<{ types: { key: string; label: string }[]; items: Exc[] }>(`/exceptions${type ? `?type=${type}` : ""}`),
    refetchInterval: 30000,
  });
  const types = q.data?.types ?? [];
  return (
    <View style={{ flex: 1, backgroundColor: colors.surface }} testID="exceptions-screen">
      <ScreenHeader title="Exceptions" subtitle="Newest first" back />
      <View style={{ height: 56, borderBottomWidth: 1, borderBottomColor: colors.divider }}>
        <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: space.sm, paddingHorizontal: space.lg, alignItems: "center" }}>
          <Chip label="All" selected={!type} onPress={() => setType("")} testID="exceptions-filter-all" />
          {types.map((t) => (
            <Chip key={t.key} label={t.label} selected={type === t.key} onPress={() => setType(t.key)} testID={`exceptions-filter-${t.key}`} />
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
          keyExtractor={(e) => e.id}
          contentContainerStyle={{ padding: space.lg, gap: space.sm }}
          refreshControl={<RefreshControl refreshing={q.isRefetching} onRefresh={() => { q.refetch(); }} tintColor={colors.brandPrimary} />}
          ListEmptyComponent={<EmptyState icon="check-circle" title="No exceptions" body="Inactivity, signal loss, GPS risk, missed check-in, late arrival, report and follow-up alerts appear here." testID="exceptions-empty" />}
          renderItem={({ item }) => (
            <View testID={`exception-row-${item.id}`} style={{ padding: space.md, borderRadius: 12, backgroundColor: colors.surfaceSecondary, borderWidth: 1, borderColor: colors.border, gap: space.xs }}>
              <View style={{ flexDirection: "row", alignItems: "center", gap: space.sm, flexWrap: "wrap" }}>
                <Badge label={item.severity === "high" ? "High" : item.severity === "low" ? "Low" : "Medium"} tone={item.severity === "high" ? "error" : item.severity === "low" ? "neutral" : "warning"} />
                {item.status === "resolved" ? <Badge label="Resolved" tone="success" /> : item.status === "acknowledged" ? <Badge label="Acknowledged" tone="warning" /> : <Badge label="Open" tone="brand" />}
                {item.escalation_level ? <Badge label={`Escalated L${item.escalation_level}`} tone="error" /> : null}
                <T variant="caption" color="muted">
                  {item.date} · {item.time}
                </T>
              </View>
              <T variant="bodyStrong" testID={`exception-label-${item.id}`}>
                {item.label}
              </T>
              <T color="muted">{item.user.name}</T>
              <View style={{ flexDirection: "row", gap: space.sm, flexWrap: "wrap" }}>
                {item.is_alert ? <Button label="Details" compact icon="info" testID={`exception-details-${item.id}`} onPress={() => router.push(`/alert/${item.id}`)} /> : null}
                <Button label="View on map" compact variant="secondary" icon="map" testID={`exception-view-map-${item.id}`} onPress={() => router.push(`/live?focus=${item.user.id}`)} />
                <Button label="Route" compact variant="ghost" icon="navigation" testID={`exception-route-${item.id}`} onPress={() => router.push(`/route?user=${item.user.id}&date=${item.date}`)} />
              </View>
            </View>
          )}
        />
      )}
    </View>
  );
}
