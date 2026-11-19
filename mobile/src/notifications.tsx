// In-app notification centre: realtime over the existing WebSocket (+ 30 s polling fallback), bell with unread count.
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "expo-router";
import { ReactNode, useEffect } from "react";
import { Pressable, View } from "react-native";

import { api, getApiToken, WS_URL } from "@/src/api";
import { useTheme } from "@/src/theme";
import { useToast } from "@/src/toast";
import { Icon, T } from "@/src/ui";

export type AppNotification = {
  id: string;
  kind: string;
  title: string;
  body: string;
  link: { type: "meeting" | "plan" | "follow_up" | "alert" | "summary" | "customer"; id: string; date?: string } | null;
  actions: string[];
  read: boolean;
  date: string;
  time: string;
};
export type NotificationList = { items: AppNotification[]; unread: number };
export const NOTIF_KEY = ["notifications"];

export function useNotifications() {
  return useQuery({ queryKey: NOTIF_KEY, queryFn: () => api<NotificationList>("/notifications"), refetchInterval: 30000 });
}

/** Opens the related meeting / plan / follow-up. */
export function useOpenNotification() {
  const router = useRouter();
  const qc = useQueryClient();
  return async (n: AppNotification) => {
    if (!n.read) {
      const r = await api<{ unread: number }>(`/notifications/${n.id}/read`, { method: "POST" }).catch(() => null);
      qc.setQueryData<NotificationList>(NOTIF_KEY, (old) => old && { items: old.items.map((x) => (x.id === n.id ? { ...x, read: true } : x)), unread: r?.unread ?? old.unread });
    }
    const l = n.link;
    if (!l) return;
    if (l.type === "meeting") router.push(`/meeting/${l.id}`);
    else if (l.type === "plan") router.push(`/plan?employee=${l.id}${l.date ? `&date=${l.date}` : ""}`);
    else if (l.type === "alert") router.push(`/alert/${l.id}`);
    else if (l.type === "summary") router.push(`/summary/${l.id}`);
    else if (l.type === "customer") router.push(`/customer/${l.id}`);
    else router.push("/follow-ups");
  };
}

export function NotificationsProvider({ children }: { children: ReactNode }) {
  const qc = useQueryClient();
  const toast = useToast();
  useEffect(() => {
    let ws: WebSocket | null = null;
    let closed = false;
    let retry: ReturnType<typeof setTimeout>;
    let ping: ReturnType<typeof setInterval>;
    const connect = (delay = 1000) => {
      const token = getApiToken();
      if (!token) return;
      ws = new WebSocket(`${WS_URL}?token=${encodeURIComponent(token)}`);
      ws.onopen = () => {
        ping = setInterval(() => ws?.readyState === 1 && ws.send(JSON.stringify({ type: "ping" })), 25000);
      };
      ws.onmessage = (e) => {
        try {
          const m = JSON.parse(String(e.data));
          if (m.type !== "notification") return;
          const n = m.notification as AppNotification;
          qc.setQueryData<NotificationList>(NOTIF_KEY, (old) => ({ items: [n, ...(old?.items ?? []).filter((x) => x.id !== n.id)], unread: m.unread }));
          if (n.link?.type === "meeting") {
            qc.invalidateQueries({ queryKey: ["meeting", n.link.id] });
            qc.invalidateQueries({ queryKey: ["meetings"] });
            qc.invalidateQueries({ queryKey: ["plan"] });
          }
          toast(n.title);
        } catch {
          // ignore malformed frames
        }
      };
      ws.onclose = () => {
        clearInterval(ping);
        if (!closed) retry = setTimeout(() => connect(Math.min(delay * 2, 15000)), delay);
      };
    };
    connect();
    return () => {
      closed = true;
      clearTimeout(retry);
      clearInterval(ping);
      ws?.close();
    };
  }, [qc, toast]);
  return <>{children}</>;
}

export function NotificationBell() {
  const router = useRouter();
  const { colors } = useTheme();
  const q = useNotifications();
  const n = q.data?.unread ?? 0;
  return (
    <Pressable onPress={() => router.push("/notifications")} testID="notification-bell" accessibilityLabel={`Notifications, ${n} unread`} hitSlop={6}
      style={({ pressed }) => ({ width: 44, height: 44, borderRadius: 22, alignItems: "center", justifyContent: "center", backgroundColor: colors.surfaceSecondary, opacity: pressed ? 0.7 : 1 })}>
      <Icon name="bell" size={20} color="onSurface" />
      {n > 0 ? (
        <View testID="notification-unread-count" style={{ position: "absolute", top: 4, right: 4, minWidth: 18, height: 18, borderRadius: 9, paddingHorizontal: 4, backgroundColor: colors.error, alignItems: "center", justifyContent: "center" }}>
          <T variant="caption" style={{ color: colors.onError, fontSize: 11, lineHeight: 14 }}>{n > 99 ? "99+" : String(n)}</T>
        </View>
      ) : null}
    </Pressable>
  );
}
