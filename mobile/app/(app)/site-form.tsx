import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useLocalSearchParams, useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { View } from "react-native";
import { KeyboardAwareScrollView } from "react-native-keyboard-controller";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { api } from "@/src/api";
import { useTheme } from "@/src/theme";
import { useToast } from "@/src/toast";
import { Banner, Button, ScreenHeader, space } from "@/src/ui";
import { emptySite, NO_LOCATION, SiteFields, siteBody, SiteForm as SF } from "@/src/visits/site-fields";
import type { CustomerDetail } from "@/app/(app)/customer/[id]";

export default function SiteForm() {
  const { customer, site } = useLocalSearchParams<{ customer: string; site?: string }>();
  const router = useRouter();
  const qc = useQueryClient();
  const toast = useToast();
  const insets = useSafeAreaInsets();
  const { colors } = useTheme();
  const c = useQuery({ queryKey: ["customer", customer], queryFn: () => api<CustomerDetail>(`/customers/${customer}`) });
  const [form, setForm] = useState<SF | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!c.data || form) return;
    const s = c.data.sites.find((x) => x.id === site);
    setForm(s ? { name: s.name, address: s.address, lat: s.lat != null ? String(s.lat) : "", lng: s.lng != null ? String(s.lng) : "", radius_m: String(s.radius_m ?? "") } : emptySite(150));
  }, [c.data, form, site]);

  const save = async () => {
    if (!form) return;
    setError(null);
    let body;
    try {
      body = siteBody(form);
    } catch {
      return setError(NO_LOCATION);
    }
    setBusy(true);
    try {
      const res = await api<CustomerDetail>(site ? `/customers/${customer}/sites/${site}` : `/customers/${customer}/sites`, { method: site ? "PATCH" : "POST", body });
      qc.setQueryData(["customer", customer], res);
      toast("Site saved");
      router.back();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  };

  return (
    <View style={{ flex: 1, backgroundColor: colors.surface }} testID="site-form-screen">
      <ScreenHeader title={site ? "Edit site" : "Add site"} subtitle={c.data?.name} back />
      {form ? (
        <KeyboardAwareScrollView bottomOffset={24} keyboardShouldPersistTaps="handled" contentContainerStyle={{ padding: space.lg, gap: space.lg, paddingBottom: insets.bottom + space.xl }}>
          {error && error !== NO_LOCATION ? <Banner message={error} testID="site-form-error" /> : null}
          <SiteFields value={form} onChange={setForm} error={error === NO_LOCATION ? error : null} />
          <Button label="Save site" loading={busy} onPress={save} testID="site-save-button" />
        </KeyboardAwareScrollView>
      ) : null}
    </View>
  );
}
