import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { ScrollView, Switch, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { api } from "@/src/api";
import { PushPrompt } from "@/src/push";
import { useTheme } from "@/src/theme";
import { useToast } from "@/src/toast";
import { Card, ErrorState, ScreenHeader, Skeleton, space, T } from "@/src/ui";

type Cat = { key: string; label: string; in_app: boolean; push: boolean; email: boolean; whatsapp?: boolean; whatsapp_available?: boolean };
type Prefs = { categories: Cat[]; note: string };

export default function NotificationSettings() {
  const { colors } = useTheme();
  const insets = useSafeAreaInsets();
  const qc = useQueryClient();
  const toast = useToast();
  const [saving, setSaving] = useState<string | null>(null);
  const q = useQuery({ queryKey: ["notification-prefs"], queryFn: () => api<Prefs>("/me/notification-prefs") });

  const toggle = async (cat: string, ch: "push" | "email" | "whatsapp", v: boolean) => {
    setSaving(`${cat}-${ch}`);
    const prev = q.data;
    qc.setQueryData<Prefs>(["notification-prefs"], (o) => o && { ...o, categories: o.categories.map((c) => (c.key === cat ? { ...c, [ch]: v } : c)) });
    try {
      qc.setQueryData(["notification-prefs"], await api<Prefs>("/me/notification-prefs", { method: "PUT", body: { categories: { [cat]: { [ch]: v } } } }));
    } catch (e) {
      qc.setQueryData(["notification-prefs"], prev);
      toast(e instanceof Error ? e.message : "Something went wrong", "error");
    } finally {
      setSaving(null);
    }
  };

  return (
    <View style={{ flex: 1, backgroundColor: colors.surface }} testID="notification-settings-screen">
      <ScreenHeader title="Notifications" subtitle="Choose how you hear about each kind of update" back />
      {q.isLoading ? (
        <View style={{ padding: space.lg, gap: space.sm }}>
          <Skeleton />
          <Skeleton />
        </View>
      ) : q.error || !q.data ? (
        <ErrorState message={(q.error as Error)?.message ?? "Not found"} onRetry={() => q.refetch()} />
      ) : (
        <ScrollView contentContainerStyle={{ padding: space.lg, gap: space.md, paddingBottom: insets.bottom + space.xl + 72 }}>
          <PushPrompt />
          <View style={{ flexDirection: "row", paddingHorizontal: space.md }}>
            <T variant="caption" color="muted" style={{ flex: 1 }}>
              Category
            </T>
            <T variant="caption" color="muted" style={{ width: 64, textAlign: "center" }}>
              Push
            </T>
            <T variant="caption" color="muted" style={{ width: 64, textAlign: "center" }}>
              Email
            </T>
            <T variant="caption" color="muted" style={{ width: 64, textAlign: "center" }}>
              WhatsApp
            </T>
          </View>
          {q.data.categories.map((c) => (
            <Card key={c.key} style={{ flexDirection: "row", alignItems: "center", gap: space.sm }} testID={`prefs-row-${c.key}`}>
              <View style={{ flex: 1, minWidth: 0 }}>
                <T variant="bodyStrong">{c.label}</T>
                <T variant="caption" color="muted">
                  In-app: always on
                </T>
              </View>
              {(["push", "email", "whatsapp"] as const).map((ch) => (
                <View key={ch} style={{ width: 64, alignItems: "center" }}>
                  {ch === "whatsapp" && !c.whatsapp_available ? <T color="muted">—</T> : <Switch
                    value={!!c[ch]}
                    disabled={saving === `${c.key}-${ch}`}
                    onValueChange={(v) => toggle(c.key, ch, v)}
                    trackColor={{ true: colors.brandPrimary, false: colors.border }}
                    testID={`prefs-${c.key}-${ch}-switch`}
                  />}
                </View>
              ))}
            </Card>
          ))}
          <T variant="caption" color="muted" testID="prefs-note">
            {q.data.note} Email for “Alerts & escalations” is sent only when an alert is escalated.
          </T>
        </ScrollView>
      )}
    </View>
  );
}
