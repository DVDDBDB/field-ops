import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useLocalSearchParams, useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { View } from "react-native";
import { KeyboardAwareScrollView } from "react-native-keyboard-controller";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { api } from "@/src/api";
import { DateField, TimeField, useCompanyNow } from "@/src/pickers";
import { useSession } from "@/src/auth";
import { SelectField } from "@/src/select";
import { useTheme } from "@/src/theme";
import { useToast } from "@/src/toast";
import { Banner, Button, Chip, Input, ScreenHeader, space, T } from "@/src/ui";
import type { CustomerMeta } from "@/app/(app)/(tabs)/customers";

export default function FollowUpForm() {
  const params = useLocalSearchParams<{ customer?: string; meeting?: string }>();
  const router = useRouter();
  const qc = useQueryClient();
  const toast = useToast();
  const insets = useSafeAreaInsets();
  const { colors } = useTheme();
  const { user } = useSession();
  const isFE = user.role === "field_employee";
  const meta = useQuery({ queryKey: ["customers-meta"], queryFn: () => api<CustomerMeta>("/customers/meta"), enabled: !isFE });
  const customers = useQuery({ queryKey: ["customers", "all"], queryFn: () => api<{ items: { id: string; name: string }[] }>("/customers?limit=1000") });
  const now = useCompanyNow();
  const [f, setF] = useState({ customer: params.customer ?? "", date: "", time: "", remarks: "", responsible: user.id });
  useEffect(() => {
    if (now.today) setF((x) => ({ ...x, date: x.date || now.slotDate, time: x.time || now.nextSlot }));
  }, [now.today, now.nextSlot, now.slotDate]);
  const [repeat, setRepeat] = useState<{ freq: string; until: string }>({ freq: "none", until: "" });
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof f) => (v: string) => setF((x) => ({ ...x, [k]: v }));

  const save = async () => {
    setError(null);
    if (!f.customer) return setError("Choose a customer");
    setBusy(true);
    try {
      await api("/follow-ups", { method: "POST", body: { customer_id: f.customer, meeting_id: params.meeting || undefined, date: f.date, time: f.time, remarks: f.remarks, responsible_id: f.responsible, repeat: repeat.freq === "none" ? undefined : { freq: repeat.freq, until: repeat.until || undefined } } });
      qc.invalidateQueries({ queryKey: ["follow-ups"] });
      qc.invalidateQueries({ queryKey: ["customer", f.customer] });
      if (params.meeting) qc.invalidateQueries({ queryKey: ["meeting", params.meeting] });
      toast("Follow-up added");
      if (router.canGoBack()) router.back();
      else router.replace("/follow-ups");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  };

  return (
    <View style={{ flex: 1, backgroundColor: colors.surface }} testID="follow-up-form-screen">
      <ScreenHeader title="Add follow-up" back />
      <KeyboardAwareScrollView bottomOffset={24} keyboardShouldPersistTaps="handled" contentContainerStyle={{ padding: space.lg, gap: space.lg, paddingBottom: insets.bottom + space.xl }}>
        {error ? <Banner message={error} testID="follow-up-form-error" /> : null}
        <SelectField label="Customer" placeholder="Choose a customer" options={(customers.data?.items ?? []).map((c) => ({ value: c.id, label: c.name }))} value={f.customer ? [f.customer] : []} onChange={(v) => set("customer")(v[0] ?? "")} testID="follow-up-customer-select" />
        <View style={{ flexDirection: "row", gap: space.sm }}>
          <View style={{ flex: 1 }}>
            <DateField label="Date" value={f.date} onChange={set("date")} minDate={now.today || undefined} testID="follow-up-date-input" />
          </View>
          <View style={{ flex: 1 }}>
            <TimeField label="Time" value={f.time} onChange={set("time")} minTime={now.minTimeFor(f.date)} testID="follow-up-time-input" />
          </View>
        </View>
        <Input label="Remarks" value={f.remarks} onChangeText={set("remarks")} multiline testID="follow-up-remarks-input" />
        <View style={{ gap: space.xs }} testID="follow-up-repeat-section">
          <T variant="label" color="onSurfaceTertiary">Repeat</T>
          <View style={{ flexDirection: "row", gap: space.sm }}>
            {[["none", "Does not repeat"], ["weekly", "Weekly"], ["monthly", "Monthly"]].map(([k, l]) => (
              <Chip key={k} label={l} selected={repeat.freq === k} onPress={() => setRepeat((r) => ({ ...r, freq: k }))} testID={`follow-up-repeat-${k}`} />
            ))}
          </View>
          {repeat.freq !== "none" ? <DateField label="Ends on (optional)" value={repeat.until} onChange={(v) => setRepeat((r) => ({ ...r, until: v }))} minDate={f.date || undefined} testID="follow-up-repeat-until" /> : null}
        </View>
        {!isFE ? (
          <SelectField
            label="Responsible employee"
            placeholder="Choose"
            options={[{ value: user.id, label: `${user.name} (me)` }, ...(meta.data?.employees ?? []).map((e) => ({ value: e.id, label: e.name }))]}
            value={[f.responsible]}
            onChange={(v) => set("responsible")(v[0] ?? user.id)}
            testID="follow-up-responsible-select"
          />
        ) : null}
        <Button label="Save follow-up" loading={busy} onPress={save} testID="follow-up-save-button" />
      </KeyboardAwareScrollView>
    </View>
  );
}
