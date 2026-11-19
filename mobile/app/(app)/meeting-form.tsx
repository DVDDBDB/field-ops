import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useLocalSearchParams, useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { ScrollView, View } from "react-native";
import { KeyboardAwareScrollView } from "react-native-keyboard-controller";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { api, ApiError } from "@/src/api";
import { DateField, TimeField, useCompanyNow } from "@/src/pickers";
import { useSession } from "@/src/auth";
import { SelectField } from "@/src/select";
import { useTheme } from "@/src/theme";
import { useToast } from "@/src/toast";
import { Banner, Button, Chip, Input, ScreenHeader, Sheet, space, T } from "@/src/ui";
import { addDays, MeetingDetail, PRIORITIES } from "@/src/visits/types";
import type { CustomerMeta } from "@/app/(app)/(tabs)/customers";
import type { CustomerDetail } from "@/app/(app)/customer/[id]";

const DURATIONS = [15, 30, 45, 60, 90, 120];

export default function MeetingForm() {
  const params = useLocalSearchParams<{ customer?: string; employee?: string }>();
  const router = useRouter();
  const qc = useQueryClient();
  const toast = useToast();
  const insets = useSafeAreaInsets();
  const { colors } = useTheme();
  const { user } = useSession();
  const isFE = user.role === "field_employee";
  const meta = useQuery({ queryKey: ["customers-meta"], queryFn: () => api<CustomerMeta>("/customers/meta") });
  const customers = useQuery({ queryKey: ["customers", "all"], queryFn: () => api<{ items: { id: string; name: string; address: string }[] }>("/customers?limit=1000") });
  const now = useCompanyNow();
  const today = now.today;
  const [f, setF] = useState({
    customer: params.customer ?? "",
    site: "",
    contact: "",
    purpose: "",
    priority: "medium",
    date: "",
    start: "",
    duration: "30",
    timing: "flexible",
    employee: params.employee ?? (isFE ? user.id : ""),
  });
  const [repeat, setRepeat] = useState<{ freq: string; weekdays: number[]; until: string }>({ freq: "none", weekdays: [], until: "" });
  const [error, setError] = useState<string | null>(null);
  const [overlap, setOverlap] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const cust = useQuery({ queryKey: ["customer", f.customer], queryFn: () => api<CustomerDetail>(`/customers/${f.customer}`), enabled: !!f.customer });

  useEffect(() => {
    if (today) setF((x) => ({ ...x, date: x.date || now.slotDate, start: x.start || now.nextSlot }));
  }, [today, now.nextSlot, now.slotDate]);
  useEffect(() => {
    const c = cust.data;
    if (!c) return;
    setF((x) => ({
      ...x,
      site: c.sites.some((s) => s.id === x.site) ? x.site : (c.sites[0]?.id ?? ""),
      contact: c.contacts.some((p) => p.id === x.contact) ? x.contact : (c.contacts[0]?.id ?? ""),
      employee: x.employee || c.assigned_employee.id,
    }));
  }, [cust.data]);

  const set = (k: keyof typeof f) => (v: string) => setF((x) => ({ ...x, [k]: v }));
  const save = async (confirm = false) => {
    setError(null);
    if (!f.customer || !f.site) return setError("Choose a customer and site");
    if (!f.date || !f.start) return setError("Choose the date and start time");
    const leaveUnassigned = !isFE && f.priority === "urgent" && !f.employee;
    if (!f.employee && !leaveUnassigned) return setError("Choose the employee");
    if (repeat.freq === "weekly" && !repeat.weekdays.length) return setError("Choose the weekdays this meeting repeats on");
    setBusy(true);
    try {
      const res = await api<MeetingDetail>("/meetings", {
        method: "POST",
        body: {
          customer_id: f.customer,
          site_id: f.site,
          contact_id: f.contact || undefined,
          purpose: f.purpose,
          priority: f.priority,
          date: f.date,
          start_time: f.start,
          duration_min: Number(f.duration),
          timing: f.timing,
          employee_id: f.employee || undefined,
          unassigned: !isFE && f.priority === "urgent" && !f.employee ? true : undefined,
          confirm_overlap: confirm,
          repeat: repeat.freq === "none" ? undefined : { freq: repeat.freq, weekdays: repeat.weekdays, until: repeat.until || undefined },
        },
      });
      setOverlap(null);
      qc.invalidateQueries({ queryKey: ["meetings"] });
      qc.invalidateQueries({ queryKey: ["customer", f.customer] });
      toast("Meeting scheduled");
      router.replace(`/meeting/${res.id}`);
    } catch (e) {
      if (e instanceof ApiError && e.status === 409) setOverlap(e.message);
      else setError(e instanceof Error ? e.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  };

  const c = cust.data;
  return (
    <View style={{ flex: 1, backgroundColor: colors.surface }} testID="meeting-form-screen">
      <ScreenHeader title="Schedule meeting" back />
      <KeyboardAwareScrollView bottomOffset={24} keyboardShouldPersistTaps="handled" contentContainerStyle={{ padding: space.lg, gap: space.lg, paddingBottom: insets.bottom + space.xl }}>
        {error ? <Banner message={error} testID="meeting-form-error" /> : null}
        <SelectField label="Customer" placeholder="Choose a customer" options={(customers.data?.items ?? []).map((x) => ({ value: x.id, label: x.name, sub: x.address }))} value={f.customer ? [f.customer] : []} onChange={(v) => set("customer")(v[0] ?? "")} testID="meeting-customer-select" />
        {c ? (
          <>
            <SelectField label="Site" placeholder="Choose a site" options={c.sites.map((s) => ({ value: s.id, label: s.name, sub: s.has_location ? s.address : "Add a map location for this site" }))} value={f.site ? [f.site] : []} onChange={(v) => set("site")(v[0] ?? "")} testID="meeting-site-select" hint="Address and GPS location come from the site" />
            <SelectField label="Contact" placeholder="No contact" options={c.contacts.map((p) => ({ value: p.id, label: p.name, sub: p.designation }))} value={f.contact ? [f.contact] : []} onChange={(v) => set("contact")(v[0] ?? "")} testID="meeting-contact-select" />
          </>
        ) : null}
        <Input label="Purpose" value={f.purpose} onChangeText={set("purpose")} placeholder="e.g. Product demo" testID="meeting-purpose-input" />
        <View style={{ gap: space.xs }}>
          <T variant="label" color="onSurfaceTertiary">Priority</T>
          <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: space.sm }}>
            {PRIORITIES.map((p) => (
              <Chip key={p.key} label={p.label} selected={f.priority === p.key} onPress={() => set("priority")(p.key)} testID={`meeting-priority-${p.key}`} />
            ))}
          </ScrollView>
        </View>
        <View style={{ gap: space.xs }}>
          <DateField label="Date" value={f.date} onChange={set("date")} testID="meeting-date-input" />
          <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: space.sm }}>
            <Chip label="Today" selected={f.date === today} onPress={() => set("date")(today)} testID="meeting-date-today" />
            <Chip label="Tomorrow" selected={!!today && f.date === addDays(today, 1)} onPress={() => set("date")(addDays(today, 1))} testID="meeting-date-tomorrow" />
          </ScrollView>
        </View>
        <TimeField label="Start time" value={f.start} onChange={set("start")} testID="meeting-start-input" />
        <View style={{ gap: space.xs }}>
          <T variant="label" color="onSurfaceTertiary">Duration</T>
          <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: space.sm }}>
            {DURATIONS.map((d) => (
              <Chip key={d} label={`${d} min`} selected={f.duration === String(d)} onPress={() => set("duration")(String(d))} testID={`meeting-duration-${d}`} />
            ))}
          </ScrollView>
        </View>
        <View style={{ gap: space.xs }}>
          <T variant="label" color="onSurfaceTertiary">Timing</T>
          <View style={{ flexDirection: "row", gap: space.sm }}>
            <Chip label="Fixed" selected={f.timing === "fixed"} onPress={() => set("timing")("fixed")} testID="meeting-timing-fixed" />
            <Chip label="Flexible" selected={f.timing === "flexible"} onPress={() => set("timing")("flexible")} testID="meeting-timing-flexible" />
          </View>
        </View>
        <View style={{ gap: space.xs }} testID="meeting-repeat-section">
          <T variant="label" color="onSurfaceTertiary">Repeat</T>
          <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: space.sm }}>
            {[["none", "Does not repeat"], ["daily", "Daily"], ["weekly", "Weekly"], ["monthly", "Monthly"]].map(([k, l]) => (
              <Chip key={k} label={l} selected={repeat.freq === k} onPress={() => setRepeat((r) => ({ ...r, freq: k }))} testID={`meeting-repeat-${k}`} />
            ))}
          </ScrollView>
          {repeat.freq === "weekly" ? (
            <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: space.sm }}>
              {["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map((d, i) => (
                <Chip key={d} label={d} selected={repeat.weekdays.includes(i)} onPress={() => setRepeat((r) => ({ ...r, weekdays: r.weekdays.includes(i) ? r.weekdays.filter((x) => x !== i) : [...r.weekdays, i].sort() }))} testID={`meeting-repeat-day-${i}`} />
              ))}
            </ScrollView>
          ) : null}
          {repeat.freq !== "none" ? <DateField label="Ends on (optional)" value={repeat.until} onChange={(v) => setRepeat((r) => ({ ...r, until: v }))} testID="meeting-repeat-until" /> : null}
        </View>
        {!isFE ? (
          <SelectField label="Assigned employee" placeholder="Choose an employee" options={[...(meta.data?.employees ?? []).map((e) => ({ value: e.id, label: e.name })), { value: user.id, label: `${user.name} (me)` }]} value={f.employee ? [f.employee] : []} onChange={(v) => set("employee")(v[0] ?? "")} testID="meeting-employee-select" />
        ) : null}
        {!isFE && f.priority === "urgent" && !f.employee ? (
          <T variant="caption" color="muted" testID="meeting-unassigned-hint">Leave the employee empty to assign it next with “Find best employee”.</T>
        ) : null}
        <Button label="Schedule meeting" loading={busy && !overlap} onPress={() => save(false)} testID="meeting-save-button" />
      </KeyboardAwareScrollView>
      <Sheet visible={!!overlap} onClose={() => setOverlap(null)} title="Overlapping meeting" testID="meeting-overlap-sheet">
        <View style={{ gap: space.md }}>
          <Banner tone="warning" message={overlap ?? ""} testID="meeting-overlap-message" />
          <Button label="Save anyway" loading={busy} onPress={() => save(true)} testID="meeting-overlap-confirm-button" />
          <Button label="Change time" variant="outline" onPress={() => setOverlap(null)} testID="meeting-overlap-cancel-button" />
        </View>
      </Sheet>
    </View>
  );
}
