import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useLocalSearchParams, useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { ScrollView, View } from "react-native";

import { api, Person } from "@/src/api";
import { Option, SelectField } from "@/src/select";
import { useTheme } from "@/src/theme";
import { useToast } from "@/src/toast";
import { Banner, Button, Card, ErrorState, ListRow, ScreenHeader, Skeleton, space, T } from "@/src/ui";

export default function Reassign() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const router = useRouter();
  const qc = useQueryClient();
  const toast = useToast();
  const { colors } = useTheme();
  const person = useQuery({ queryKey: ["user", id], queryFn: () => api<Person>(`/users/${id}`) });
  const sups = useQuery({ queryKey: ["eligible", "field_employee"], queryFn: () => api<{ items: Person[] }>("/users/eligible-managers?role=field_employee") });
  const [primary, setPrimary] = useState<string[]>([]);
  const [additional, setAdditional] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (person.data) {
      setPrimary(person.data.manager_id ? [person.data.manager_id] : []);
      setAdditional(person.data.additional_supervisor_ids);
    }
  }, [person.data]);

  const options: Option[] = (sups.data?.items ?? []).map((s) => ({
    value: s.id,
    label: s.name,
    sub: s.regions.map((r) => r.name).join(", ") || "No region · reports to Admin",
  }));

  const save = async () => {
    setError(null);
    if (!primary[0]) {
      setError("Choose a supervisor for this field employee");
      return;
    }
    setBusy(true);
    try {
      await api(`/users/${id}/reassign`, {
        method: "POST",
        body: { primary_supervisor_id: primary[0], additional_supervisor_ids: additional.filter((a) => a !== primary[0]) },
      });
      qc.invalidateQueries();
      toast("Reassigned");
      router.back();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  };

  const p = person.data;
  return (
    <View style={{ flex: 1, backgroundColor: colors.surface }} testID="reassign-screen">
      <ScreenHeader title="Reassign" subtitle={p?.name} back />
      {person.isLoading ? (
        <View style={{ padding: space.lg }}>
          <Skeleton height={160} />
        </View>
      ) : person.error || !p ? (
        <ErrorState message={(person.error as Error)?.message ?? "Not found"} onRetry={person.refetch} />
      ) : (
        <ScrollView contentContainerStyle={{ padding: space.lg, gap: space.lg, paddingBottom: space.xxl }}>
          <Card style={{ paddingVertical: space.xs }}>
            <ListRow icon="user-check" label="Current primary supervisor" value={p.manager?.name ?? "—"} testID="reassign-current-primary" />
            <ListRow icon="users" label="Current additional supervisors" value={p.additional_supervisors.map((a) => a.name).join(", ") || "None"} last />
          </Card>
          <T color="muted">Moving the primary supervisor removes {p.name.split(" ")[0]} from the old team and adds them to the new one. The region follows the new supervisor.</T>
          {error ? <Banner message={error} testID="reassign-error-message" /> : null}
          <SelectField label="New primary supervisor" placeholder="Choose a supervisor" testID="reassign-primary-select" options={options} value={primary} onChange={(v) => { setPrimary(v); setAdditional((a) => a.filter((x) => x !== v[0])); }} />
          <SelectField
            label="Additional supervisors"
            placeholder="None"
            testID="reassign-additional-select"
            options={options.filter((o) => o.value !== primary[0])}
            value={additional}
            onChange={setAdditional}
            multiple
          />
          <Button label="Save reassignment" testID="reassign-submit-button" loading={busy} onPress={save} />
        </ScrollView>
      )}
    </View>
  );
}
