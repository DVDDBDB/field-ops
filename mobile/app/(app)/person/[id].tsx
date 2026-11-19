import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useLocalSearchParams, useRouter } from "expo-router";
import { useState } from "react";
import { ScrollView, View } from "react-native";

import { api, Person } from "@/src/api";
import { useSession } from "@/src/auth";
import { TempPasswordSheet } from "@/src/temp-password";
import { useToast } from "@/src/toast";
import { useTheme } from "@/src/theme";
import { Avatar, Badge, Banner, Button, Card, ErrorState, ListRow, ScreenHeader, SectionTitle, Sheet, Skeleton, space, T } from "@/src/ui";

export default function PersonDetail() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const router = useRouter();
  const qc = useQueryClient();
  const toast = useToast();
  const { colors } = useTheme();
  const { user: me } = useSession();
  const { data: p, isLoading, error, refetch } = useQuery({ queryKey: ["user", id], queryFn: () => api<Person>(`/users/${id}`) });
  const [confirm, setConfirm] = useState<null | "deactivate" | "reactivate" | "reset">(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [tempPassword, setTempPassword] = useState<string | null>(null);

  const action = useMutation({
    mutationFn: (kind: "deactivate" | "reactivate" | "reset") =>
      api(`/users/${id}/${kind === "reset" ? "reset-password" : kind}`, { method: "POST" }),
    onSuccess: (res: any, kind) => {
      qc.invalidateQueries();
      setConfirm(null);
      if (kind === "reset") setTempPassword(res.temporary_password);
      else toast(kind === "deactivate" ? "Deactivated. Their sessions were ended." : "Reactivated");
    },
    onError: (e: Error) => setActionError(e.message),
  });

  const open = (k: "deactivate" | "reactivate" | "reset") => {
    setActionError(null);
    setConfirm(k);
  };

  return (
    <View style={{ flex: 1, backgroundColor: colors.surface }} testID="person-detail-screen">
      <ScreenHeader title={p?.name ?? "Person"} subtitle={p?.role_label} back />
      {isLoading ? (
        <View style={{ padding: space.lg, gap: space.md }}>
          <Skeleton height={140} />
          <Skeleton height={200} />
        </View>
      ) : error || !p ? (
        <ErrorState message={(error as Error)?.message ?? "Not found"} onRetry={refetch} />
      ) : (
        <ScrollView contentContainerStyle={{ padding: space.lg, gap: space.xl, paddingBottom: space.xxl }}>
          <Card style={{ padding: 0, overflow: "hidden" }}>
            <View style={{ height: 56, backgroundColor: colors.brandTertiary }} />
            <View style={{ paddingHorizontal: space.lg, paddingBottom: space.lg, marginTop: -28 }}>
              <View style={{ borderRadius: 34, borderWidth: 3, borderColor: colors.surfaceSecondary, alignSelf: "flex-start" }}>
                <Avatar name={p.name} size={60} />
              </View>
              <T variant="title" style={{ marginTop: space.sm }} testID="person-detail-name">
                {p.name}
              </T>
              <View style={{ flexDirection: "row", gap: space.xs, flexWrap: "wrap", marginTop: space.xs }}>
                <Badge label={p.role_label} tone="brand" testID="person-detail-role" />
                {p.status !== "active" ? <Badge label="Inactive" tone="error" testID="person-detail-inactive-badge" /> : <Badge label="Active" tone="success" />}
                {p.is_demo ? <Badge label="Demo" tone="demo" /> : null}
              </View>
            </View>
          </Card>

          <Card style={{ paddingVertical: space.xs }}>
            <ListRow icon="mail" label="Email" value={p.email} testID="person-detail-email" />
            <ListRow icon="phone" label="Phone" value={p.phone} testID="person-detail-phone" />
            <ListRow icon="hash" label="Employee code" value={p.employee_code} />
            <ListRow icon="map-pin" label={p.role === "regional_manager" ? "Regions" : "Region"} value={p.regions.map((r) => r.name).join(", ") || "No region"} testID="person-detail-regions" />
            {p.role !== "super_admin" ? (
              <ListRow
                icon="user-check"
                label={p.role === "field_employee" ? "Primary supervisor" : "Reports to"}
                value={p.manager?.name ?? "—"}
                testID="person-detail-primary-supervisor"
                last={p.role !== "field_employee" && p.role !== "supervisor" && p.role !== "regional_manager"}
              />
            ) : null}
            {p.role === "field_employee" ? (
              <ListRow
                icon="users"
                label="Additional supervisors"
                value={p.additional_supervisors.map((a) => a.name).join(", ") || "None"}
                testID="person-detail-additional-supervisors"
                last
              />
            ) : null}
            {p.role !== "field_employee" && p.role !== "admin" && p.role !== "super_admin" ? (
              <ListRow icon="users" label="Team members" value={String(p.team_count ?? 0)} testID="person-detail-team-count" last />
            ) : null}
          </Card>

          <Button label="Visit history" variant="outline" icon="clock" onPress={() => router.push(`/visit-history?user=${p.id}`)} testID="person-visit-history-button" />
          <Button label="Day plan" variant="outline" icon="map" onPress={() => router.push(`/plan?employee=${p.id}`)} testID="person-day-plan-button" />

          {p.can && Object.values(p.can).some(Boolean) && p.id !== me.id ? (
            <View style={{ gap: space.sm }} testID="person-actions">
              <SectionTitle>Manage</SectionTitle>
              {p.can.edit ? <Button label="Edit profile" variant="outline" icon="edit-2" onPress={() => router.push(`/person-form?id=${p.id}`)} testID="person-edit-button" /> : null}
              {p.can.reassign ? <Button label="Reassign supervisor" variant="outline" icon="shuffle" onPress={() => router.push(`/reassign?id=${p.id}`)} testID="person-reassign-button" /> : null}
              {p.can.reset_password ? <Button label="Reset password" variant="outline" icon="key" onPress={() => open("reset")} testID="person-reset-password-button" /> : null}
              {p.can.deactivate ? <Button label="Deactivate" variant="danger" icon="user-x" onPress={() => open("deactivate")} testID="person-deactivate-button" /> : null}
              {p.can.reactivate ? <Button label="Reactivate" variant="secondary" icon="user-check" onPress={() => open("reactivate")} testID="person-reactivate-button" /> : null}
            </View>
          ) : null}
        </ScrollView>
      )}

      <Sheet
        visible={!!confirm}
        onClose={() => setConfirm(null)}
        title={confirm === "deactivate" ? `Deactivate ${p?.name}?` : confirm === "reactivate" ? `Reactivate ${p?.name}?` : `Reset ${p?.name}'s password?`}
        testID="person-confirm-sheet"
      >
        <View style={{ gap: space.md }}>
          <T color="muted">
            {confirm === "deactivate"
              ? "They will be signed out everywhere and can't sign in until reactivated."
              : confirm === "reactivate"
                ? "They will be able to sign in again."
                : "Their current password stops working and they're signed out. You'll get a new temporary password to share."}
          </T>
          {actionError ? <Banner message={actionError} testID="person-action-error" /> : null}
          <Button
            label={confirm === "deactivate" ? "Deactivate" : confirm === "reactivate" ? "Reactivate" : "Reset password"}
            variant={confirm === "deactivate" ? "danger" : "primary"}
            loading={action.isPending}
            onPress={() => confirm && action.mutate(confirm)}
            testID="person-confirm-button"
          />
          <Button label="Cancel" variant="ghost" onPress={() => setConfirm(null)} testID="person-cancel-button" />
        </View>
      </Sheet>
      <TempPasswordSheet password={tempPassword} name={p?.name ?? ""} onClose={() => setTempPassword(null)} />
    </View>
  );
}
