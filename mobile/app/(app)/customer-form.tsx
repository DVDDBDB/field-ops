import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useLocalSearchParams, useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { ScrollView, View } from "react-native";
import { KeyboardAwareScrollView } from "react-native-keyboard-controller";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { api } from "@/src/api";
import { useSession } from "@/src/auth";
import { SelectField } from "@/src/select";
import { useTheme } from "@/src/theme";
import { useToast } from "@/src/toast";
import { Banner, Button, Chip, Input, ScreenHeader, SectionTitle, space, T } from "@/src/ui";
import { emptySite, NO_LOCATION, SiteFields, siteBody, SiteForm } from "@/src/visits/site-fields";
import type { CustomerMeta } from "@/app/(app)/(tabs)/customers";
import type { CustomerDetail } from "@/app/(app)/customer/[id]";

export default function CustomerForm() {
  const { id } = useLocalSearchParams<{ id?: string }>();
  const router = useRouter();
  const qc = useQueryClient();
  const toast = useToast();
  const insets = useSafeAreaInsets();
  const { colors } = useTheme();
  const { user } = useSession();
  const isFE = user.role === "field_employee";
  const meta = useQuery({ queryKey: ["customers-meta"], queryFn: () => api<CustomerMeta>("/customers/meta") });
  const existing = useQuery({ queryKey: ["customer", id], queryFn: () => api<CustomerDetail>(`/customers/${id}`), enabled: !!id });
  const [form, setForm] = useState({ name: "", category: "", status: "lead", tags: "", notes: "", employee: "", supervisor: "" });
  const [site, setSite] = useState<SiteForm>(emptySite());
  const [contact, setContact] = useState({ name: "", designation: "", phone: "", email: "" });
  const [error, setError] = useState<string | null>(null);
  const [siteError, setSiteError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [loaded, setLoaded] = useState(false);

  useEffect(() => {
    if (meta.data && !id && !site.radius_m) setSite(emptySite(meta.data.default_radius_m));
  }, [meta.data, id, site.radius_m]);
  useEffect(() => {
    const c = existing.data;
    if (c && !loaded) {
      setForm({ name: c.name, category: c.category, status: c.status, tags: c.tags.join(", "), notes: c.notes, employee: c.assigned_employee.id, supervisor: c.assigned_supervisor.id ?? "" });
      setLoaded(true);
    }
  }, [existing.data, loaded]);

  const set = (k: keyof typeof form) => (v: string) => setForm((f) => ({ ...f, [k]: v }));
  const save = async () => {
    setError(null);
    setSiteError(null);
    if (!form.name.trim()) return setError("Enter the customer name");
    if (!form.category) return setError("Choose a category");
    const base = { name: form.name, category: form.category, status: form.status, tags: form.tags.split(","), notes: form.notes };
    let sites: unknown[] = [];
    if (!id) {
      try {
        sites = [siteBody(site)];
      } catch {
        setSiteError(NO_LOCATION);
        return setError(NO_LOCATION);
      }
    }
    setBusy(true);
    try {
      let res: CustomerDetail;
      if (id) {
        const c = existing.data!;
        const reassign = !isFE && (form.employee !== c.assigned_employee.id || (form.supervisor && form.supervisor !== c.assigned_supervisor.id));
        res = await api<CustomerDetail>(`/customers/${id}`, { method: "PATCH", body: { ...base, ...(reassign ? { assigned_employee_id: form.employee, assigned_supervisor_id: form.supervisor || undefined } : {}) } });
      } else {
        const contacts = contact.name.trim() ? [{ ...contact, phone: contact.phone.trim() ? `+91${contact.phone.replace(/\D/g, "").slice(-10)}` : "" }] : [];
        res = await api<CustomerDetail>("/customers", {
          method: "POST",
          body: { ...base, sites, contacts, assigned_employee_id: form.employee || undefined, assigned_supervisor_id: form.supervisor || undefined },
        });
      }
      qc.setQueryData(["customer", res.id], res);
      qc.invalidateQueries({ queryKey: ["customers"] });
      qc.invalidateQueries({ queryKey: ["customers-meta"] });
      toast(id ? "Customer saved" : "Customer added");
      if (id) router.back();
      else router.replace(`/customer/${res.id}`);
    } catch (e) {
      const msg = e instanceof Error ? e.message : "Something went wrong";
      if (msg === NO_LOCATION) setSiteError(msg);
      setError(msg);
    } finally {
      setBusy(false);
    }
  };

  const m = meta.data;
  return (
    <View style={{ flex: 1, backgroundColor: colors.surface }} testID="customer-form-screen">
      <ScreenHeader title={id ? "Edit customer" : "New customer"} back />
      <KeyboardAwareScrollView bottomOffset={24} keyboardShouldPersistTaps="handled" contentContainerStyle={{ padding: space.lg, gap: space.lg, paddingBottom: insets.bottom + space.xl }}>
        {error ? <Banner message={error} testID="customer-form-error" /> : null}
        <Input label="Company name" value={form.name} onChangeText={set("name")} placeholder="e.g. Test Traders" testID="customer-name-input" />
        <SelectField label="Category" placeholder="Choose a category" options={(m?.categories ?? []).map((c) => ({ value: c, label: c }))} value={form.category ? [form.category] : []} onChange={(v) => set("category")(v[0] ?? "")} testID="customer-category-select" />
        <View style={{ gap: space.xs }}>
          <T variant="label" color="onSurfaceTertiary">
            Status
          </T>
          {isFE && !id ? (
            <T color="muted" testID="customer-status-lead-note">New customers you add start as Lead.</T>
          ) : (
            <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: space.sm }}>
              {(m?.statuses ?? []).map((s) => (
                <Chip key={s.key} label={s.label} selected={form.status === s.key} onPress={() => set("status")(s.key)} testID={`customer-status-option-${s.key}`} />
              ))}
            </ScrollView>
          )}
        </View>
        <Input label="Tags" value={form.tags} onChangeText={set("tags")} placeholder="pune, new" hint="Separate tags with commas" autoCapitalize="none" testID="customer-tags-input" />
        <Input label="Notes" value={form.notes} onChangeText={set("notes")} multiline testID="customer-notes-input" />
        {!isFE ? (
          <>
            <SelectField label="Assigned employee" placeholder="Choose an employee" options={(m?.employees ?? []).map((e) => ({ value: e.id, label: e.name }))} value={form.employee ? [form.employee] : []} onChange={(v) => set("employee")(v[0] ?? "")} testID="customer-employee-select" />
            <SelectField label="Assigned supervisor" placeholder="Employee's supervisor (default)" options={(m?.supervisors ?? []).map((e) => ({ value: e.id, label: e.name }))} value={form.supervisor ? [form.supervisor] : []} onChange={(v) => set("supervisor")(v[0] ?? "")} testID="customer-supervisor-select" hint="Leave empty to use the employee's primary supervisor" />
          </>
        ) : !id ? (
          <T color="muted">Assigned to you and your supervisor.</T>
        ) : null}
        {!id ? (
          <>
            <View>
              <SectionTitle>First site</SectionTitle>
              <SiteFields value={site} onChange={setSite} error={siteError} />
            </View>
            <View style={{ gap: space.md }}>
              <SectionTitle>Contact (optional)</SectionTitle>
              <Input label="Name" value={contact.name} onChangeText={(v) => setContact({ ...contact, name: v })} testID="customer-contact-name-input" />
              <Input label="Designation" value={contact.designation} onChangeText={(v) => setContact({ ...contact, designation: v })} testID="customer-contact-designation-input" />
              <Input label="Phone" prefix="+91" value={contact.phone} onChangeText={(v) => setContact({ ...contact, phone: v })} keyboardType="phone-pad" testID="customer-contact-phone-input" />
              <Input label="Email" value={contact.email} onChangeText={(v) => setContact({ ...contact, email: v })} autoCapitalize="none" keyboardType="email-address" testID="customer-contact-email-input" />
            </View>
          </>
        ) : null}
        <Button label={id ? "Save changes" : "Save customer"} loading={busy} onPress={save} testID="customer-save-button" />
      </KeyboardAwareScrollView>
    </View>
  );
}
