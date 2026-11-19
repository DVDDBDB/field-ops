import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { View } from "react-native";
import { KeyboardAwareScrollView } from "react-native-keyboard-controller";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { api, Company } from "@/src/api";
import { useAuth, useSession } from "@/src/auth";
import { SelectField } from "@/src/select";
import { useTheme } from "@/src/theme";
import { useToast } from "@/src/toast";
import { Badge, Banner, Button, Card, Input, ListRow, ScreenHeader, space } from "@/src/ui";

export default function CompanySettings() {
  const { company, capabilities } = useSession();
  const { refresh } = useAuth();
  const qc = useQueryClient();
  const toast = useToast();
  const insets = useSafeAreaInsets();
  const { colors } = useTheme();
  const options = useQuery({ queryKey: ["company-options"], queryFn: () => api<{ timezones: string[]; currencies: string[] }>("/company/options") });
  const [name, setName] = useState(company.name);
  const [tz, setTz] = useState(company.timezone);
  const [cur, setCur] = useState(company.currency);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const editable = capabilities.edit_company;

  const tzs = Array.from(new Set([...(options.data?.timezones ?? []), company.timezone]));
  const curs = Array.from(new Set([...(options.data?.currencies ?? []), company.currency]));

  const save = async () => {
    setError(null);
    setBusy(true);
    try {
      await api<Company>("/company", { method: "PATCH", body: { name, timezone: tz, currency: cur } });
      await refresh();
      qc.invalidateQueries({ queryKey: ["dashboard"] });
      toast("Company settings saved");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  };

  return (
    <View style={{ flex: 1, backgroundColor: colors.surface }} testID="company-settings-screen">
      <ScreenHeader title="Company settings" subtitle={company.is_demo ? "Demo company" : undefined} back right={company.is_demo ? <Badge label="Demo" tone="demo" /> : undefined} />
      <KeyboardAwareScrollView
        bottomOffset={24}
        keyboardShouldPersistTaps="handled"
        contentContainerStyle={{ padding: space.lg, gap: space.lg, paddingBottom: insets.bottom + space.xl, maxWidth: 640, width: "100%", alignSelf: "center" }}
      >
        {error ? <Banner message={error} testID="company-settings-error" /> : null}
        {!editable ? <Banner tone="warning" message="Only a Super Admin can change company settings." /> : null}
        <Input label="Company name" testID="company-name-input" value={name} onChangeText={setName} editable={editable} />
        <SelectField label="Timezone" placeholder="Choose timezone" testID="company-timezone-select" options={tzs.map((t) => ({ value: t, label: t }))} value={[tz]} onChange={(v) => v[0] && setTz(v[0])} disabled={!editable} />
        <SelectField label="Currency" placeholder="Choose currency" testID="company-currency-select" options={curs.map((c) => ({ value: c, label: c === "INR" ? "INR (₹)" : c }))} value={[cur]} onChange={(v) => v[0] && setCur(v[0])} disabled={!editable} />
        <Card style={{ paddingVertical: space.xs }}>
          <ListRow icon="phone" label="Phone format" value={`${company.phone_prefix} · 10-digit mobile`} />
          <ListRow icon="navigation" label="Distance unit" value={company.distance_unit} last />
        </Card>
        {editable ? <Button label="Save settings" testID="company-save-button" loading={busy} onPress={save} /> : null}
      </KeyboardAwareScrollView>
    </View>
  );
}
