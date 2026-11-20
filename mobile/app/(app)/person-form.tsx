import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useLocalSearchParams, useRouter } from "expo-router";
import { useEffect, useMemo, useState } from "react";
import { KeyboardAwareScrollView } from "react-native-keyboard-controller";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { api, Person, RegionStat, Role, ROLE_LABELS } from "@/src/api";
import { useSession } from "@/src/auth";
import { Option, SelectField } from "@/src/select";
import { useTheme } from "@/src/theme";
import { useToast } from "@/src/toast";
import { Banner, Button, Chip, ErrorState, Input, ScreenHeader, Skeleton, space, T } from "@/src/ui";
import { View } from "react-native";
import { TempPasswordSheet } from "@/src/temp-password";

type Form = {
  name: string;
  email: string;
  phone: string;
  employee_code: string;
  role: Role | "";
  region_ids: string[];
  manager_id: string;
  additional_supervisor_ids: string[];
  travel_mode: "two_wheeler" | "car";
};

const EMPTY: Form = { name: "", email: "", phone: "", employee_code: "", role: "", region_ids: [], manager_id: "", additional_supervisor_ids: [], travel_mode: "two_wheeler" };

export default function PersonForm() {
  const { id } = useLocalSearchParams<{ id?: string }>();
  const editing = !!id;
  const router = useRouter();
  const qc = useQueryClient();
  const toast = useToast();
  const insets = useSafeAreaInsets();
  const { colors } = useTheme();
  const { user: me, capabilities } = useSession();
  const isSupervisorActor = me.role === "supervisor";

  const existing = useQuery({ queryKey: ["user", id], queryFn: () => api<Person>(`/users/${id}`), enabled: editing });
  const regions = useQuery({ queryKey: ["regions"], queryFn: () => api<{ items: RegionStat[] }>("/regions") });
  const [form, setForm] = useState<Form>({ ...EMPTY, role: capabilities.creatable_roles.includes("field_employee") ? "field_employee" : "" });
  const [loaded, setLoaded] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [created, setCreated] = useState<{ id: string; name: string; password: string } | null>(null);

  useEffect(() => {
    if (existing.data && !loaded) {
      const p = existing.data;
      setForm({
        name: p.name,
        email: p.email,
        phone: (p.phone ?? "").replace(/^\+91/, ""),
        employee_code: p.employee_code ?? "",
        role: p.role,
        region_ids: p.region_ids,
        manager_id: p.manager_id ?? "",
        additional_supervisor_ids: p.additional_supervisor_ids,
        travel_mode: p.travel_mode ?? "two_wheeler",
      });
      setLoaded(true);
    }
  }, [existing.data, loaded]);

  const role = form.role;
  const managers = useQuery({
    queryKey: ["eligible", role],
    queryFn: () => api<{ items: Person[] }>(`/users/eligible-managers?role=${role}`),
    enabled: !!role && role !== "super_admin" && !isSupervisorActor,
  });
  const supervisors = useQuery({
    queryKey: ["eligible", "field_employee"],
    queryFn: () => api<{ items: Person[] }>("/users/eligible-managers?role=field_employee"),
    enabled: role === "field_employee" && !isSupervisorActor,
  });

  const set = <K extends keyof Form>(k: K) => (v: Form[K]) => setForm((f) => ({ ...f, [k]: v }));

  const roleOptions: Option[] = useMemo(() => {
    const roles = new Set<Role>(capabilities.creatable_roles);
    if (editing && existing.data) roles.add(existing.data.role);
    return [...roles].map((r) => ({ value: r, label: ROLE_LABELS[r] }));
  }, [capabilities.creatable_roles, editing, existing.data]);

  const regionOptions: Option[] = (regions.data?.items ?? []).map((r) => ({ value: r.id, label: r.name, sub: r.description }));
  const selectedRegion = form.region_ids[0];
  const managerOptions: Option[] = (managers.data?.items ?? [])
    .filter((m) => m.id !== id)
    .sort((a, b) => Number(b.region_ids.includes(selectedRegion ?? "")) - Number(a.region_ids.includes(selectedRegion ?? "")))
    .map((m) => ({ value: m.id, label: m.name, sub: [m.role_label, m.regions.map((r) => r.name).join(", ") || "No region"].join(" · ") }));
  const additionalOptions: Option[] = (supervisors.data?.items ?? [])
    .filter((m) => m.id !== form.manager_id)
    .map((m) => ({ value: m.id, label: m.name, sub: m.regions.map((r) => r.name).join(", ") || "No region" }));

  const canChangeRole = !editing || !!existing.data?.can?.change_role;
  const limited = isSupervisorActor; // supervisors may only edit basic profile fields
  const showRegion = role && role !== "super_admin" && role !== "admin" && !limited;
  const showManager = role && role !== "super_admin" && !limited;

  const submit = async () => {
    setError(null);
    if (!form.role) {
      setError("Choose a role");
      return;
    }
    setBusy(true);
    try {
      const phone = form.phone.trim() ? `+91${form.phone.replace(/\D/g, "")}` : null;
      if (editing && existing.data) {
        const p = existing.data;
        const body: Record<string, unknown> = {};
        if (form.name !== p.name) body.name = form.name;
        if (phone !== (p.phone ?? null)) body.phone = phone;
        if ((form.employee_code || null) !== (p.employee_code ?? null)) body.employee_code = form.employee_code;
        if (form.travel_mode !== (p.travel_mode ?? "two_wheeler")) body.travel_mode = form.travel_mode;
        if (!limited) {
          if (form.email !== p.email) body.email = form.email;
          if (form.role !== p.role) body.role = form.role;
          if (JSON.stringify(form.region_ids) !== JSON.stringify(p.region_ids)) body.region_ids = form.region_ids;
          if ((form.manager_id || null) !== p.manager_id) body.manager_id = form.manager_id || null;
          if (JSON.stringify(form.additional_supervisor_ids) !== JSON.stringify(p.additional_supervisor_ids))
            body.additional_supervisor_ids = form.additional_supervisor_ids;
        }
        await api(`/users/${id}`, { method: "PATCH", body });
        qc.invalidateQueries();
        toast("Changes saved");
        router.back();
      } else {
        const res = await api<{ user: Person; temporary_password: string }>("/users", {
          method: "POST",
          body: {
            name: form.name,
            email: form.email.trim(),
            phone,
            employee_code: form.employee_code,
            role: form.role,
            region_ids: form.region_ids,
            manager_id: form.manager_id || null,
            additional_supervisor_ids: role === "field_employee" ? form.additional_supervisor_ids : [],
          },
        });
        qc.invalidateQueries();
        setCreated({ id: res.user.id, name: res.user.name, password: res.temporary_password });
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  };

  const supervisorError = error === "Choose a supervisor for this field employee" ? error : null;

  return (
    <View style={{ flex: 1, backgroundColor: colors.surface }} testID="person-form-screen">
      <ScreenHeader title={editing ? "Edit person" : "Add person"} subtitle={editing ? existing.data?.name : "A temporary password is created for them"} back />
      {editing && existing.isLoading ? (
        <View style={{ padding: space.lg, gap: space.md }}>
          <Skeleton />
          <Skeleton />
        </View>
      ) : editing && existing.error ? (
        <ErrorState message={(existing.error as Error).message} onRetry={existing.refetch} />
      ) : (
        <KeyboardAwareScrollView
          bottomOffset={24}
          keyboardShouldPersistTaps="handled"
          contentContainerStyle={{ padding: space.lg, gap: space.lg, paddingBottom: insets.bottom + space.xl, maxWidth: 640, width: "100%", alignSelf: "center" }}
        >
          {error ? <Banner message={error} testID="person-form-error-message" /> : null}
          <Input label="Full name" testID="person-form-name-input" value={form.name} onChangeText={set("name")} placeholder="e.g. Rakesh Gupta" />
          <Input
            label="Email"
            testID="person-form-email-input"
            value={form.email}
            onChangeText={set("email")}
            placeholder="name@company.in"
            keyboardType="email-address"
            autoCapitalize="none"
            autoCorrect={false}
            editable={!limited}
          />
          <Input
            label="Mobile number"
            testID="person-form-phone-input"
            value={form.phone}
            onChangeText={(v) => {
              let digits = v.replace(/\D/g, "");
              if (digits.length > 10 && digits.startsWith("91")) digits = digits.slice(2);
              set("phone")(digits.slice(0, 10));
            }}
            placeholder="9876543210"
            keyboardType="phone-pad"
            prefix="+91"
          />
          <Input label="Employee code" testID="person-form-code-input" value={form.employee_code} onChangeText={set("employee_code")} placeholder="e.g. ACM-301" autoCapitalize="characters" />
          {editing && form.role === "field_employee" ? (
            <View style={{ gap: space.xs }}>
              <T variant="label" color="onSurfaceTertiary">Vehicle (travel allowance rate)</T>
              <View style={{ flexDirection: "row", gap: space.sm }}>
                {(
                  [
                    ["two_wheeler", "Two-wheeler"],
                    ["car", "Car"],
                  ] as const
                ).map(([k, l]) => (
                  <Chip key={k} label={l} selected={form.travel_mode === k} onPress={() => setForm((f) => ({ ...f, travel_mode: k }))} testID={`person-form-vehicle-${k}`} />
                ))}
              </View>
            </View>
          ) : null}
          {!limited ? (
            <SelectField
              label="Role"
              placeholder="Choose a role"
              testID="person-form-role-select"
              options={roleOptions}
              value={form.role ? [form.role] : []}
              disabled={!canChangeRole}
              hint={!canChangeRole ? "You can't change this person's role" : undefined}
              onChange={(v) => setForm((f) => ({ ...f, role: (v[0] as Role) ?? "", manager_id: "", additional_supervisor_ids: [], region_ids: [] }))}
            />
          ) : null}
          {showRegion ? (
            <SelectField
              label={role === "regional_manager" ? "Regions" : "Region"}
              placeholder={role === "supervisor" ? "No region (reports to Admin)" : "Choose a region"}
              testID="person-form-region-select"
              options={regionOptions}
              multiple={role === "regional_manager"}
              value={form.region_ids}
              onChange={set("region_ids")}
              hint={role === "field_employee" ? "Defaults to the supervisor's region" : undefined}
            />
          ) : null}
          {showManager ? (
            <SelectField
              label={role === "field_employee" ? "Primary supervisor" : "Reports to"}
              placeholder={role === "field_employee" ? "Choose a supervisor" : "Choose a manager"}
              testID="person-form-manager-select"
              options={managerOptions}
              value={form.manager_id ? [form.manager_id] : []}
              onChange={(v) => {
                if (v[0] && error === "Choose a supervisor for this field employee") setError(null);
                setForm((f) => ({ ...f, manager_id: v[0] ?? "", additional_supervisor_ids: f.additional_supervisor_ids.filter((x) => x !== v[0]) }));
              }}
              error={supervisorError}
            />
          ) : null}
          {role === "field_employee" && !limited ? (
            <SelectField
              label="Additional supervisors (optional)"
              placeholder="None"
              testID="person-form-additional-select"
              options={additionalOptions}
              multiple
              value={form.additional_supervisor_ids}
              onChange={set("additional_supervisor_ids")}
            />
          ) : null}
          <Button label={editing ? "Save changes" : "Add person"} testID="person-form-submit-button" loading={busy} onPress={submit} />
        </KeyboardAwareScrollView>
      )}
      <TempPasswordSheet
        password={created?.password ?? null}
        name={created?.name ?? ""}
        onClose={() => {
          const target = created?.id;
          setCreated(null);
          if (target) router.replace(`/person/${target}`);
        }}
      />
    </View>
  );
}
