import { useQuery } from "@tanstack/react-query";
import { useFocusEffect, useRouter } from "expo-router";
import { useCallback } from "react";
import { FlatList, Pressable, RefreshControl, View } from "react-native";

import { api } from "@/src/api";
import { useTheme } from "@/src/theme";
import { EmptyState, Icon, radius, ScreenHeader, space, T } from "@/src/ui";

export default function PlansApproval() {
  const router = useRouter();
  const { colors } = useTheme();
  const q = useQuery({ queryKey: ["plans-awaiting"], queryFn: () => api<{ items: { id: string; employee: { id: string; name: string }; date: string; stops: number }[] }>("/plans/awaiting-approval") });
  const { refetch } = q;
  useFocusEffect(useCallback(() => { refetch(); }, [refetch]));
  return (
    <View style={{ flex: 1, backgroundColor: colors.surface }} testID="plans-approval-screen">
      <ScreenHeader title="Plans to approve" back />
      <FlatList
        data={q.data?.items ?? []}
        keyExtractor={(i) => i.id}
        contentContainerStyle={{ padding: space.lg, gap: space.sm }}
        refreshControl={<RefreshControl refreshing={q.isRefetching} onRefresh={() => { q.refetch(); }} tintColor={colors.brandPrimary} />}
        ListEmptyComponent={q.isLoading ? undefined : <EmptyState icon="check-circle" title="Nothing to approve" body="Submitted day plans from your team appear here." testID="plans-approval-empty" />}
        renderItem={({ item }) => (
          <Pressable onPress={() => router.push(`/plan?employee=${item.employee.id}&date=${item.date}`)} testID={`plans-approval-row-${item.id}`} style={({ pressed }) => ({ flexDirection: "row", alignItems: "center", gap: space.md, padding: space.md, borderRadius: radius.lg, borderWidth: 1, borderColor: colors.border, backgroundColor: colors.surfaceSecondary, opacity: pressed ? 0.7 : 1 })}>
            <View style={{ flex: 1 }}>
              <T variant="bodyStrong">{item.employee.name}</T>
              <T variant="caption" color="muted">{item.date} · Submitted</T>
            </View>
            <Icon name="chevron-right" size={18} color="muted" />
          </Pressable>
        )}
      />
    </View>
  );
}
