import { useEffect, useState } from "react";
import { Copy } from "lucide-react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { useApi, useBranches, useDepartments, useRegions } from "@/lib/hooks";
import { useSession } from "@/lib/auth";
import { queryClient } from "@/lib/query";
import { Banner, ErrorBox, Field, Modal, Select, Spinner } from "@/components/common";
import { MultiSelect } from "@/components/MultiSelect";
import { Button } from "@/components/ui/button";

const ROLE_LABELS = { super_admin: "Super Admin", admin: "Admin", regional_manager: "Regional Manager", supervisor: "Supervisor", field_employee: "Field Employee" };
const EMPTY = { name: "", email: "", phone: "", employee_code: "", role: "", region_ids: [], manager_id: "", additional_supervisor_ids: [], branch_id: "", department_id: "", travel_mode: "two_wheeler" };
const SUPERVISOR_ERR = "Choose a supervisor for this field employee";

export function TempPassword({ name, password, testId = "temp-password" }) {
  return (
    <div className="space-y-2" data-testid={testId}>
      <Banner tone="success">{`One-time temporary password for ${name}. Share it securely — it won't be shown again.`}</Banner>
      <div className="flex items-center gap-2 rounded-lg border border-border bg-muted/50 px-4 py-3">
        <code className="flex-1 font-mono text-base font-bold tracking-wider" data-testid={`${testId}-value`}>{password}</code>
        <Button size="sm" variant="ghost" onClick={() => { navigator.clipboard?.writeText(password); toast.success("Copied"); }} data-testid={`${testId}-copy`}><Copy className="h-4 w-4" /></Button>
      </div>
    </div>
  );
}

/** Add / edit person with the Phase 1 rules (messages come from the backend). */
export function PersonDialog({ open, onOpenChange, person }) {
  const s = useSession();
  const [form, setForm] = useState(EMPTY);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const [created, setCreated] = useState(null);
  const regions = useRegions();
  const branches = useBranches();
  const deps = useDepartments();
  const role = form.role;
  const managers = useApi(open && role ? `/users/eligible-managers?role=${role}` : null);
  const supervisors = useApi(open && role === "field_employee" ? "/users/eligible-managers?role=field_employee" : null);
  const set = (p) => setForm((f) => ({ ...f, ...p }));
  const roles = person ? Object.keys(ROLE_LABELS) : s.capabilities.creatable_roles || [];

  useEffect(() => {
    if (!open) return;
    setError(null);
    setCreated(null);
    setForm(person ? { ...EMPTY, ...Object.fromEntries(Object.keys(EMPTY).map((k) => [k, person[k] ?? EMPTY[k]])) } : EMPTY);
  }, [open, person]);

  const save = async () => {
    setBusy(true);
    setError(null);
    try {
      const body = { ...form, phone: form.phone || null, employee_code: form.employee_code || null, manager_id: form.manager_id || null, branch_id: form.branch_id || null, department_id: form.department_id || null, additional_supervisor_ids: role === "field_employee" ? form.additional_supervisor_ids : [] };
      if (!person) delete body.travel_mode; // set after creation (edit) — same as mobile
      if (person && role !== "field_employee") delete body.travel_mode;
      if (person && body.travel_mode === (person.travel_mode || "two_wheeler")) delete body.travel_mode;
      if (person) {
        const patch = {};
        Object.keys(body).forEach((k) => JSON.stringify(body[k]) !== JSON.stringify(person[k] ?? (Array.isArray(body[k]) ? [] : null)) && (patch[k] = body[k]));
        await api(`/users/${person.id}`, { method: "PATCH", body: patch });
        toast.success("Saved");
        onOpenChange(false);
      } else {
        const r = await api("/users", { method: "POST", body });
        setCreated({ name: r.user.name, password: r.temporary_password });
      }
      queryClient.invalidateQueries();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  };

  const regionOpts = (regions.data?.items || []).map((r) => [r.id, r.name]);
  const supErr = error?.message === SUPERVISOR_ERR ? SUPERVISOR_ERR : null;
  return (
    <Modal open={open} onOpenChange={onOpenChange} title={person ? `Edit ${person.name}` : "Add person"} testId="person-dialog" className="sm:max-w-xl">
      {created ? (
        <>
          <TempPassword name={created.name} password={created.password} />
          <div className="flex justify-end"><Button onClick={() => onOpenChange(false)} data-testid="person-created-done">Done</Button></div>
        </>
      ) : (
        <>
          <div className="grid grid-cols-2 gap-4">
            <Field label="Full name" htmlFor="person-name"><input id="person-name" className="fp-input" value={form.name} onChange={(e) => set({ name: e.target.value })} data-testid="person-name-input" /></Field>
            <Field label="Email" htmlFor="person-email"><input id="person-email" type="email" className="fp-input" value={form.email} onChange={(e) => set({ email: e.target.value })} data-testid="person-email-input" /></Field>
            <Field label="Phone" htmlFor="person-phone"><input id="person-phone" className="fp-input" placeholder="+91" value={form.phone || ""} onChange={(e) => set({ phone: e.target.value })} data-testid="person-phone-input" /></Field>
            <Field label="Employee code" htmlFor="person-code"><input id="person-code" className="fp-input" value={form.employee_code || ""} onChange={(e) => set({ employee_code: e.target.value })} data-testid="person-code-input" /></Field>
            <Field label="Role" htmlFor="person-role">
              <Select id="person-role" data-testid="person-role-select" value={role} disabled={person && !person.can?.change_role} onChange={(v) => set({ role: v, manager_id: "", additional_supervisor_ids: [], region_ids: [] })} placeholder="Choose a role" options={roles.map((r) => [r, ROLE_LABELS[r]])} />
            </Field>
            <Field label={role === "regional_manager" ? "Regions" : "Region"} htmlFor="person-region" hint={role === "field_employee" ? "Defaults to the supervisor's region" : undefined}>
              {role === "regional_manager" ? (
                <MultiSelect id="person-region" testId="person-regions-select" value={form.region_ids} onChange={(v) => set({ region_ids: v })} options={regionOpts} placeholder="Choose regions" />
              ) : (
                <Select id="person-region" data-testid="person-region-select" value={form.region_ids[0] || ""} onChange={(v) => set({ region_ids: v ? [v] : [] })} placeholder={role === "supervisor" ? "No region (reports to Admin)" : "Choose a region"} options={regionOpts} />
              )}
            </Field>
            {role && role !== "super_admin" ? (
              <Field label={role === "field_employee" ? "Primary supervisor" : "Reports to"} htmlFor="person-manager" error={supErr} className="col-span-2">
                <Select id="person-manager" data-testid="person-manager-select" value={form.manager_id} onChange={(v) => { set({ manager_id: v, additional_supervisor_ids: form.additional_supervisor_ids.filter((x) => x !== v) }); if (supErr) setError(null); }} placeholder={role === "field_employee" ? "Choose a supervisor" : "Choose a manager"} options={(managers.data?.items || []).map((u) => [u.id, `${u.name} · ${u.role_label}`])} />
              </Field>
            ) : null}
            {role === "field_employee" ? (
              <Field label="Additional supervisors" htmlFor="person-additional" className="col-span-2">
                <MultiSelect id="person-additional" testId="person-additional-select" value={form.additional_supervisor_ids} onChange={(v) => set({ additional_supervisor_ids: v })} options={(supervisors.data?.items || []).filter((u) => u.id !== form.manager_id).map((u) => [u.id, u.name])} placeholder="None" />
              </Field>
            ) : null}
            <Field label="Branch" htmlFor="person-branch">
              <Select id="person-branch" data-testid="person-branch-select" value={form.branch_id || ""} onChange={(v) => set({ branch_id: v })} placeholder="No branch" options={(branches.data?.items || []).map((b) => [b.id, b.name])} />
            </Field>
            <Field label="Department" htmlFor="person-department">
              <Select id="person-department" data-testid="person-department-select" value={form.department_id || ""} onChange={(v) => set({ department_id: v })} placeholder="No department" options={(deps.data?.items || []).map((b) => [b.id, b.name])} />
            </Field>
            {person && role === "field_employee" ? (
              <Field label="Vehicle (travel allowance rate)" htmlFor="person-travel-mode">
                <Select id="person-travel-mode" data-testid="person-travel-mode-select" value={form.travel_mode || "two_wheeler"} onChange={(v) => set({ travel_mode: v })} options={[["two_wheeler", "Two-wheeler"], ["car", "Car"]]} />
              </Field>
            ) : null}
          </div>
          {error && !supErr ? <ErrorBox error={error} testId="person-form-error-message" /> : null}
          <div className="flex justify-end gap-2">
            <Button variant="outline" onClick={() => onOpenChange(false)} data-testid="person-cancel-button">Cancel</Button>
            <Button onClick={save} disabled={busy || !form.name.trim() || !form.email.trim() || !role} data-testid="person-save-button">{busy ? <Spinner /> : null} {person ? "Save changes" : "Add person"}</Button>
          </div>
        </>
      )}
    </Modal>
  );
}

export function ReassignDialog({ open, onOpenChange, person }) {
  const sups = useApi(open ? "/users/eligible-managers?role=field_employee" : null);
  const [primary, setPrimary] = useState("");
  const [extra, setExtra] = useState([]);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (open && person) {
      setPrimary(person.manager_id || "");
      setExtra(person.additional_supervisor_ids || []);
      setError(null);
    }
  }, [open, person]);
  const save = async () => {
    setBusy(true);
    try {
      await api(`/users/${person.id}/reassign`, { method: "POST", body: { primary_supervisor_id: primary, additional_supervisor_ids: extra.filter((x) => x !== primary) } });
      toast.success(`${person.name} reassigned`);
      queryClient.invalidateQueries();
      onOpenChange(false);
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  };
  const opts = (sups.data?.items || []).map((u) => [u.id, u.name]);
  return (
    <Modal open={open} onOpenChange={onOpenChange} title={`Reassign ${person?.name || ""}`} testId="reassign-dialog"
      footer={<Button onClick={save} disabled={busy || !primary} data-testid="reassign-save-button">{busy ? <Spinner /> : null} Reassign</Button>}>
      <Field label="Primary supervisor" htmlFor="reassign-primary"><Select id="reassign-primary" data-testid="reassign-primary-select" value={primary} onChange={setPrimary} placeholder="Choose a supervisor" options={opts} /></Field>
      <Field label="Additional supervisors" htmlFor="reassign-extra"><MultiSelect id="reassign-extra" testId="reassign-additional-select" value={extra} onChange={setExtra} options={opts.filter(([v]) => v !== primary)} /></Field>
      <ErrorBox error={error} testId="reassign-error" />
    </Modal>
  );
}
