import { useEffect, useState } from "react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { useApi, useEmployees, useToday } from "@/lib/hooks";
import { queryClient } from "@/lib/query";
import { PRIORITIES } from "@/lib/fmt";
import { Banner, ErrorBox, Field, Modal, Select, Spinner } from "@/components/common";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";

const EMPTY = { customer_id: "", site_id: "", purpose: "", priority: "medium", date: "", start_time: "10:00", duration_min: 30, timing: "flexible", employee_id: "", unassigned: false, task_type_id: "" };

/** New meeting (Phase 3 rules; can be left unassigned for bulk assignment). */
export function MeetingDialog({ open, onOpenChange, initial }) {
  const today = useToday();
  const [form, setForm] = useState(EMPTY);
  const [error, setError] = useState(null);
  const [overlap, setOverlap] = useState(null);
  const [busy, setBusy] = useState(false);
  const customers = useApi(open ? "/customers?limit=1000" : null);
  const detail = useApi(form.customer_id ? `/customers/${form.customer_id}` : null);
  const emps = useEmployees();
  const types = useApi(open ? "/task-types" : null);
  const typeOpts = (types.data?.items || []).filter((t) => t.active);
  const defaultType = typeOpts.find((t) => t.is_default) || typeOpts[0];
  const set = (patch) => setForm((f) => ({ ...f, ...patch }));
  const pickType = (id) => {
    const t = typeOpts.find((x) => x.id === id);
    set({ task_type_id: id, ...(t?.default_duration ? { duration_min: t.default_duration } : {}) });
  };

  useEffect(() => {
    if (open) {
      setForm({ ...EMPTY, date: today, ...(initial || {}) });
      setError(null);
      setOverlap(null);
    }
  }, [open, today, initial]);

  const save = async (confirm_overlap = false) => {
    setBusy(true);
    setError(null);
    try {
      const body = { ...form, duration_min: Number(form.duration_min), employee_id: form.unassigned ? null : form.employee_id || null, task_type_id: form.task_type_id || defaultType?.id || null, confirm_overlap };
      await api("/meetings", { method: "POST", body });
      toast.success(form.unassigned ? "Unassigned meeting created" : "Meeting scheduled");
      queryClient.invalidateQueries();
      onOpenChange(false);
    } catch (e) {
      if (e.status === 409) setOverlap(e.message);
      else setError(e);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal open={open} onOpenChange={onOpenChange} title="New meeting" testId="meeting-dialog" className="sm:max-w-xl">
      <div className="grid grid-cols-2 gap-4">
        <Field label="Customer" htmlFor="mtg-customer" className="col-span-2">
          <Select id="mtg-customer" data-testid="meeting-customer-select" value={form.customer_id} onChange={(v) => set({ customer_id: v, site_id: "" })} placeholder="Choose a customer" options={(customers.data?.items || []).map((c) => [c.id, c.name])} />
        </Field>
        <Field label="Site" htmlFor="mtg-site" className="col-span-2">
          <Select id="mtg-site" data-testid="meeting-site-select" value={form.site_id} onChange={(v) => set({ site_id: v })} placeholder={form.customer_id ? "Choose a site" : "Choose a customer first"} options={(detail.data?.sites || []).map((s) => [s.id, `${s.name} — ${s.address}`])} />
        </Field>
        <Field label="Task type" htmlFor="mtg-task-type" className="col-span-2">
          <Select id="mtg-task-type" data-testid="meeting-task-type-select" value={form.task_type_id || defaultType?.id || ""} onChange={pickType}
            options={typeOpts.map((t) => [t.id, `${t.name}${t.form_id ? " · custom form" : ""}`])} />
        </Field>
        <Field label="Date" htmlFor="mtg-date">
          <input id="mtg-date" type="date" className="fp-input" value={form.date} onChange={(e) => set({ date: e.target.value })} data-testid="meeting-date-input" />
        </Field>
        <Field label="Start time" htmlFor="mtg-time">
          <input id="mtg-time" type="time" className="fp-input" value={form.start_time} onChange={(e) => set({ start_time: e.target.value })} data-testid="meeting-time-input" />
        </Field>
        <Field label="Duration (min)" htmlFor="mtg-duration">
          <input id="mtg-duration" type="number" min={5} step={5} className="fp-input" value={form.duration_min} onChange={(e) => set({ duration_min: e.target.value })} data-testid="meeting-duration-input" />
        </Field>
        <Field label="Priority" htmlFor="mtg-priority">
          <Select id="mtg-priority" data-testid="meeting-priority-select" disabled={form.unassigned} value={form.priority} onChange={(v) => set({ priority: v })} options={PRIORITIES} />
        </Field>
        <Field label="Timing" htmlFor="mtg-timing">
          <Select id="mtg-timing" data-testid="meeting-timing-select" value={form.timing} onChange={(v) => set({ timing: v })} options={[["flexible", "Flexible"], ["fixed", "Fixed"]]} />
        </Field>
        <Field label="Employee" htmlFor="mtg-employee">
          <Select id="mtg-employee" data-testid="meeting-employee-select" disabled={form.unassigned} value={form.employee_id} onChange={(v) => set({ employee_id: v })} placeholder="Choose an employee" options={(emps.data?.items || []).map((u) => [u.id, u.name])} />
        </Field>
        <label className="col-span-2 flex items-center gap-2 text-sm" htmlFor="mtg-unassigned">
          <Checkbox id="mtg-unassigned" checked={form.unassigned} onCheckedChange={(v) => set(v ? { unassigned: true, priority: "urgent", employee_id: "" } : { unassigned: false })} data-testid="meeting-unassigned-checkbox" />
          Leave unassigned (urgent visits only — assign later from the schedule)
        </label>
        <Field label="Purpose" htmlFor="mtg-purpose" className="col-span-2">
          <input id="mtg-purpose" className="fp-input" value={form.purpose} onChange={(e) => set({ purpose: e.target.value })} data-testid="meeting-purpose-input" placeholder="e.g. Quarterly review" />
        </Field>
      </div>
      <ErrorBox error={error} testId="meeting-form-error" />
      {overlap ? (
        <div className="space-y-2">
          <Banner tone="warning" testId="meeting-overlap-warning">{overlap}</Banner>
          <Button variant="outline" onClick={() => save(true)} disabled={busy} data-testid="meeting-save-anyway-button">
            Save anyway
          </Button>
        </div>
      ) : null}
      <div className="flex justify-end gap-2">
        <Button variant="outline" onClick={() => onOpenChange(false)} data-testid="meeting-cancel-button">
          Cancel
        </Button>
        <Button onClick={() => save(false)} disabled={busy || !form.customer_id || !form.site_id || !form.date} data-testid="meeting-save-button">
          {busy ? <Spinner /> : null} Save meeting
        </Button>
      </div>
    </Modal>
  );
}
