import { useQuery } from "@tanstack/react-query";
import { useRouter } from "expo-router";
import { FlatList, Pressable, RefreshControl, View } from "react-native";

import { api } from "@/src/api";
import { useTheme } from "@/src/theme";
import { Avatar, Badge, EmptyState, ErrorState, radius, ScreenHeader, Skeleton, space, T } from "@/src/ui";

type Row = {
  user: { id: string; name: string; employee_code: string | null };
  status: "not_checked_in" | "checked_in" | "checked_out";
  status_label: string;
  attendance: null | {
    check_in: { time: string; place: string | null; low_accuracy_label: string | null };
    check_out: { time: string; place: string | null } | null;
    working_hours_label: string;
  };
};

export default function Attendance() {
  const router = useRouter();
  const { colors } = useTheme();
  const q = useQuery({ queryKey: ["attendance-today"], queryFn: () => api<{ date: string; items: Row[]; counts: Record<string, number> }>("/attendance/today"), refetchInterval: 30000 });
  return (
    <View style={{ flex: 1, backgroundColor: colors.surface }} testID="attendance-screen">
      <ScreenHeader
        title="Today's attendance"
        subtitle={q.data ? `${q.data.counts.checked_in} checked in · ${q.data.counts.checked_out} checked out · ${q.data.counts.not_checked_in} not checked in` : undefined}
        back
      />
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
          keyExtractor={(r) => r.user.id}
          contentContainerStyle={{ padding: space.lg, gap: space.sm }}
          refreshControl={<RefreshControl refreshing={q.isRefetching} onRefresh={() => { q.refetch(); }} tintColor={colors.brandPrimary} />}
          ListEmptyComponent={<EmptyState icon="users" title="No field employees in your view" testID="attendance-empty" />}
          renderItem={({ item }) => (
            <Pressable
              testID={`attendance-row-${item.user.id}`}
              onPress={() => router.push(`/route?user=${item.user.id}`)}
              style={({ pressed }) => ({ flexDirection: "row", gap: space.md, padding: space.md, borderRadius: radius.md, backgroundColor: colors.surfaceSecondary, borderWidth: 1, borderColor: colors.border, opacity: pressed ? 0.75 : 1 })}
            >
              <Avatar name={item.user.name} size={40} />
              <View style={{ flex: 1, minWidth: 0, gap: 2 }}>
                <View style={{ flexDirection: "row", alignItems: "center", gap: space.sm }}>
                  <T variant="bodyStrong" numberOfLines={1} style={{ flex: 1 }}>
                    {item.user.name}
                  </T>
                  <Badge label={item.status_label} tone={item.status === "checked_in" ? "success" : item.status === "checked_out" ? "brand" : "neutral"} testID={`attendance-status-${item.user.id}`} />
                </View>
                {item.attendance ? (
                  <>
                    <T variant="caption" color="onSurfaceSecondary" numberOfLines={2}>
                      In {item.attendance.check_in.time} · {item.attendance.check_in.place ?? "—"}
                    </T>
                    {item.attendance.check_in.low_accuracy_label ? (
                      <T variant="caption" color="warning">
                        {item.attendance.check_in.low_accuracy_label}
                      </T>
                    ) : null}
                    {item.attendance.check_out ? (
                      <T variant="caption" color="onSurfaceSecondary" numberOfLines={2}>
                        Out {item.attendance.check_out.time} · {item.attendance.check_out.place ?? "—"}
                      </T>
                    ) : null}
                    <T variant="caption" color="muted">
                      Working hours: {item.attendance.working_hours_label}
                    </T>
                  </>
                ) : (
                  <T variant="caption" color="muted">
                    {item.user.employee_code ?? ""}
                  </T>
                )}
              </View>
            </Pressable>
          )}
        />
      )}
    </View>
  );
}
