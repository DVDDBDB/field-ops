import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { ScrollView, Switch, View } from "react-native";

import { api } from "@/src/api";
import { useAuth, useSession } from "@/src/auth";
import { useTheme } from "@/src/theme";
import { useToast } from "@/src/toast";
import { Badge, Card, ErrorState, NoAccess, ScreenHeader, Skeleton, space, T } from "@/src/ui";

type Perm = { key: string; label: string; description: string; role: string; role_label: string; enabled: boolean; default: boolean };

export default function Permissions() {
  const { colors } = useTheme();
  const { user, capabilities } = useSession();
  const { refresh } = useAuth();
  const qc = useQueryClient();
  const toast = useToast();
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["permissions"],
    queryFn: () => api<{ items: Perm[] }>("/permissions"),
    retry: false,
    enabled: capabilities.manage_permissions,
  });
  const [pending, setPending] = useState<string | null>(null);

  if (!capabilities.manage_permissions) return <NoAccess title="Permissions" />;

  const toggle = async (p: Perm, enabled: boolean) => {
    setPending(p.key);
    try {
      const res = await api<{ items: Perm[] }>(`/permissions/${p.key}`, { method: "PUT", body: { enabled } });
      qc.setQueryData(["permissions"], res);
      qc.invalidateQueries({ queryKey: ["user"] });
      refresh();
      toast(`${enabled ? "Turned on" : "Turned off"}: ${p.label}`);
    } catch (e) {
      toast(e instanceof Error ? e.message : "Couldn't update", "error");
    } finally {
      setPending(null);
    }
  };

  return (
    <View style={{ flex: 1, backgroundColor: colors.surface }} testID="permissions-screen">
      <ScreenHeader title="Permissions" subtitle="Applied on each role's next request" back />
      {isLoading ? (
        <View style={{ padding: space.lg, gap: space.md }}>
          <Skeleton height={88} />
          <Skeleton height={88} />
        </View>
      ) : error ? (
        <ErrorState message={(error as Error).message} onRetry={refetch} />
      ) : (
        <ScrollView contentContainerStyle={{ padding: space.lg, gap: space.md, paddingBottom: space.xxl }}>
          {data?.items.map((p) => {
            const locked = p.key === "admins_manage_permissions" && user.role !== "super_admin";
            return (
              <Card key={p.key} testID={`permission-card-${p.key}`}>
                <View style={{ flexDirection: "row", alignItems: "center", gap: space.md }}>
                  <View style={{ flex: 1, minWidth: 0, gap: space.xs }}>
                    <Badge label={p.role_label} tone="neutral" />
                    <T variant="bodyStrong">{p.label}</T>
                    <T variant="caption" color="muted">
                      {p.description} Default: {p.default ? "on" : "off"}.{locked ? " Only a Super Admin can change this." : ""}
                    </T>
                  </View>
                  <Switch
                    testID={`permission-toggle-${p.key}`}
                    value={p.enabled}
                    disabled={locked || pending === p.key}
                    onValueChange={(v) => toggle(p, v)}
                    trackColor={{ true: colors.brandPrimary, false: colors.borderStrong }}
                    thumbColor="#FFFFFF"
                    {...({ activeThumbColor: "#FFFFFF" } as object)}
                  />
                </View>
              </Card>
            );
          })}
        </ScrollView>
      )}
    </View>
  );
}
