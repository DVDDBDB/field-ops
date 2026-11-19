import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { FlatList, Pressable, RefreshControl, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { api } from "@/src/api";
import { UrgentResponse } from "@/src/dispatch/UrgentResponse";
import { AppNotification, NOTIF_KEY, useNotifications, useOpenNotification } from "@/src/notifications";
import { useTheme } from "@/src/theme";
import { Button, EmptyState, Icon, IconName, radius, ScreenHeader, Skeleton, space, T } from "@/src/ui";

const ICON: Record<string, IconName> = {
  urgent_assigned: "alert-octagon", urgent_accepted: "check-circle", urgent_declined: "x-circle", fixed_at_risk: "alert-triangle",
  follow_up_due: "clock", follow_up_overdue: "alert-circle", next_visit: "navigation", meeting_assigned: "calendar", meeting_reassigned: "repeat",
};

export default function NotificationsScreen() {
  const q = useNotifications();
  const open = useOpenNotification();
  const qc = useQueryClient();
  const insets = useSafeAreaInsets();
  const { colors } = useTheme();
  const [busy, setBusy] = useState(false);
  const items = q.data?.items ?? [];
  const tone = (n: AppNotification) => (n.kind.includes("urgent") || n.kind === "fixed_at_risk" || n.kind === "follow_up_overdue" ? colors.error : colors.brandPrimary);
  return (
    <View style={{ flex: 1, backgroundColor: colors.surface }} testID="notifications-screen">
      <ScreenHeader title="Notifications" back right={q.data?.unread ? <Button label="Mark all read" compact variant="ghost" loading={busy} onPress={async () => { setBusy(true); await api("/notifications/read-all", { method: "POST" }).catch(() => null); await qc.invalidateQueries({ queryKey: NOTIF_KEY }); setBusy(false); }} testID="notifications-read-all" /> : undefined} />
      {q.isLoading ? (
        <View style={{ padding: space.lg, gap: space.md }}><Skeleton height={72} /><Skeleton height={72} /></View>
      ) : (
        <FlatList
          data={items}
          keyExtractor={(n) => n.id}
          contentContainerStyle={{ padding: space.lg, gap: space.sm, paddingBottom: insets.bottom + space.xl }}
          refreshControl={<RefreshControl refreshing={q.isRefetching} onRefresh={() => { q.refetch(); }} tintColor={colors.brandPrimary} />}
          ListEmptyComponent={<EmptyState icon="bell" title="No notifications yet" body="Urgent visits, reminders and replies show up here." testID="notifications-empty" />}
          renderItem={({ item: n }) => (
            <View style={{ borderRadius: radius.lg, borderWidth: 1, borderColor: n.read ? colors.border : tone(n), backgroundColor: n.read ? colors.surface : colors.surfaceSecondary, padding: space.md, gap: space.sm }}>
              <Pressable onPress={() => open(n)} testID={`notification-${n.id}`} style={({ pressed }) => ({ flexDirection: "row", gap: space.md, opacity: pressed ? 0.7 : 1 })}>
                <Icon name={ICON[n.kind] ?? "bell"} size={20} color={n.read ? "muted" : "onSurface"} />
                <View style={{ flex: 1, minWidth: 0, gap: 2 }}>
                  <T variant="bodyStrong" testID={`notification-title-${n.id}`}>{n.title}</T>
                  {n.body ? <T variant="caption" color="onSurfaceSecondary">{n.body}</T> : null}
                  <T variant="caption" color="muted">{n.date} · {n.time}{n.read ? "" : " · New"}</T>
                </View>
              </Pressable>
              {n.actions.includes("accept") && n.link ? <UrgentResponse meetingId={n.link.id} compact /> : null}
            </View>
          )}
        />
      )}
    </View>
  );
}
