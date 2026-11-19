import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "expo-router";
import { useState } from "react";
import { View } from "react-native";
import { KeyboardAwareScrollView } from "react-native-keyboard-controller";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { api, RegionStat } from "@/src/api";
import { useSession } from "@/src/auth";
import { useTheme } from "@/src/theme";
import { useToast } from "@/src/toast";
import { Banner, Button, Card, EmptyState, ErrorState, Input, ListRow, ScreenHeader, SectionTitle, Skeleton, space, T } from "@/src/ui";

export default function Regions() {
  const { capabilities } = useSession();
  const router = useRouter();
  const qc = useQueryClient();
  const toast = useToast();
  const insets = useSafeAreaInsets();
  const { colors } = useTheme();
  const { data, isLoading, error, refetch } = useQuery({ queryKey: ["regions"], queryFn: () => api<{ items: RegionStat[] }>("/regions") });
  const [name, setName] = useState("");
  const [desc, setDesc] = useState("");
  const [formError, setFormError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const add = async () => {
    setFormError(null);
    setBusy(true);
    try {
      await api("/regions", { method: "POST", body: { name, description: desc } });
      setName("");
      setDesc("");
      qc.invalidateQueries();
      toast("Region created");
    } catch (e) {
      setFormError(e instanceof Error ? e.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  };

  return (
    <View style={{ flex: 1, backgroundColor: colors.surface }} testID="regions-screen">
      <ScreenHeader title="Regions" subtitle="Assign Regional Managers from their profile" back />
      <KeyboardAwareScrollView bottomOffset={24} keyboardShouldPersistTaps="handled" contentContainerStyle={{ padding: space.lg, gap: space.xl, paddingBottom: insets.bottom + space.xl }}>
        {isLoading ? (
          <Skeleton height={160} />
        ) : error ? (
          <ErrorState message={(error as Error).message} onRetry={refetch} />
        ) : data?.items.length ? (
          <Card style={{ paddingVertical: space.xs }} testID="regions-list">
            {data.items.map((r, i) => (
              <ListRow
                key={r.id}
                icon="map"
                label={`${r.name}${r.description ? ` · ${r.description}` : ""}`}
                value={`${r.supervisor_count} supervisors · ${r.employee_count} field employees · RM: ${r.regional_managers.map((m) => m.name).join(", ") || "none"}`}
                onPress={() => router.push(`/people?region=${r.id}`)}
                testID={`region-row-${r.id}`}
                last={i === data.items.length - 1}
              />
            ))}
          </Card>
        ) : (
          <EmptyState icon="map" title="No regions yet" body="Create regions like North, West or South." testID="regions-empty" />
        )}
        {capabilities.manage_regions ? (
          <View style={{ gap: space.md }}>
            <SectionTitle>Add a region</SectionTitle>
            {formError ? <Banner message={formError} testID="region-form-error" /> : null}
            <Input label="Region name" testID="region-name-input" value={name} onChangeText={setName} placeholder="e.g. East" />
            <Input label="Area covered (optional)" testID="region-description-input" value={desc} onChangeText={setDesc} placeholder="e.g. Kolkata & Bhubaneswar" />
            <Button label="Create region" icon="plus" testID="region-create-button" loading={busy} onPress={add} />
            <T variant="caption" color="muted">
              To give a Regional Manager regions, open their profile → Edit profile → Regions.
            </T>
          </View>
        ) : null}
      </KeyboardAwareScrollView>
    </View>
  );
}
