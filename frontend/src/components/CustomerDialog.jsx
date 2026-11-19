import { useEffect, useState } from "react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { useApi, useSupervisors } from "@/lib/hooks";
import { queryClient } from "@/lib/query";
import { ErrorBox, Field, Modal, Select, Spinner } from "@/components/common";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";

const blank = { name: "", category: "", status: "active", tags: "", notes: "", assigned_employee_id: "", assigned_supervisor_id: "", site_name: "", site_address: "", contact_name: "", contact_phone: "" };

/** Create / edit customer (Phase 3 fields). Location is stored only if provided by Places search on the backend. */
export function CustomerDialog({ open, onOpenChange, customer, onSaved }) {
  const meta = useApi(open ? "/customers/meta" : null);
  const sups = useSupervisors();
  const [form, setForm] = useState(blank);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const set = (p) => setForm((f) => ({ ...f, ...p }));

  useEffect(() => {
    if (!open) return;
    setError(null);
    setForm(
      customer
        ? { ...blank, name: customer.name, category: customer.category, status: customer.status, tags: (customer.tags || []).join(", "), notes: customer.notes || "", assigned_employee_id: customer.assigned_employee?.id || "", assigned_supervisor_id: customer.assigned_supervisor?.id || "" }
        : blank,
    );
  }, [open, customer]);

  const save = async () => {
    setBusy(true);
    setError(null);
    const common = {
      name: form.name.trim(),
      category: form.category,
      status: form.status,
      tags: form.tags.split(",").map((t) => t.trim()).filter(Boolean),
      notes: form.notes,
      assigned_employee_id: form.assigned_employee_id || null,
      assigned_supervisor_id: form.assigned_supervisor_id || null,
    };
    try {
      const res = customer
        ? await api(`/customers/${customer.id}`, { method: "PATCH", body: common })
        : await api("/customers", {
            method: "POST",
            body: {
              ...common,
              sites: form.site_address ? [{ name: form.site_name || "Main", address: form.site_address, lat: null, lng: null }] : [],
              contacts: form.contact_name ? [{ name: form.contact_name, phone: form.contact_phone, designation: "", email: "" }] : [],
            },
          });
      toast.success(customer ? "Customer updated" : "Customer created");
      queryClient.invalidateQueries();
      onOpenChange(false);
      onSaved?.(res);
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  };

  const m = meta.data;
  return (
    <Modal open={open} onOpenChange={onOpenChange} title={customer ? "Edit customer" : "New customer"} testId="customer-dialog" className="sm:max-w-xl">
      <div className="grid grid-cols-2 gap-4">
        <Field label="Name" htmlFor="cust-name" className="col-span-2">
          <input id="cust-name" className="fp-input" value={form.name} onChange={(e) => set({ name: e.target.value })} data-testid="customer-name-input" />
        </Field>
        <Field label="Category" htmlFor="cust-category">
          <Select id="cust-category" data-testid="customer-category-select" value={form.category} onChange={(v) => set({ category: v })} placeholder="Choose a category" options={(m?.categories || []).map((c) => [c, c])} />
        </Field>
        <Field label="Status" htmlFor="cust-status">
          <Select id="cust-status" data-testid="customer-status-select" value={form.status} onChange={(v) => set({ status: v })} options={(m?.statuses || []).map((s) => [s.key, s.label])} />
        </Field>
        <Field label="Assigned employee" htmlFor="cust-employee">
          <Select id="cust-employee" data-testid="customer-employee-select" value={form.assigned_employee_id} onChange={(v) => set({ assigned_employee_id: v })} placeholder="Not assigned" options={(m?.employees || []).map((u) => [u.id, u.name])} />
        </Field>
        <Field label="Supervisor" htmlFor="cust-supervisor" hint="Defaults to the employee's supervisor">
          <Select id="cust-supervisor" data-testid="customer-supervisor-select" value={form.assigned_supervisor_id} onChange={(v) => set({ assigned_supervisor_id: v })} placeholder="Default" options={(sups.data?.items || []).map((u) => [u.id, u.name])} />
        </Field>
        <Field label="Tags (comma separated)" htmlFor="cust-tags" className="col-span-2">
          <input id="cust-tags" className="fp-input" value={form.tags} onChange={(e) => set({ tags: e.target.value })} data-testid="customer-tags-input" placeholder="key-account, mumbai" />
        </Field>
        {!customer ? (
          <>
            <Field label="Site name" htmlFor="cust-site-name">
              <input id="cust-site-name" className="fp-input" value={form.site_name} onChange={(e) => set({ site_name: e.target.value })} data-testid="customer-site-name-input" placeholder="Main office" />
            </Field>
            <Field label="Site address" htmlFor="cust-site-address">
              <input id="cust-site-address" className="fp-input" value={form.site_address} onChange={(e) => set({ site_address: e.target.value })} data-testid="customer-site-address-input" />
            </Field>
            <Field label="Contact name" htmlFor="cust-contact-name">
              <input id="cust-contact-name" className="fp-input" value={form.contact_name} onChange={(e) => set({ contact_name: e.target.value })} data-testid="customer-contact-name-input" />
            </Field>
            <Field label="Contact phone" htmlFor="cust-contact-phone">
              <input id="cust-contact-phone" className="fp-input" value={form.contact_phone} onChange={(e) => set({ contact_phone: e.target.value })} data-testid="customer-contact-phone-input" placeholder="+91" />
            </Field>
          </>
        ) : null}
        <Field label="Notes" htmlFor="cust-notes" className="col-span-2">
          <Textarea id="cust-notes" value={form.notes} onChange={(e) => set({ notes: e.target.value })} data-testid="customer-notes-input" rows={3} />
        </Field>
      </div>
      <ErrorBox error={error} testId="customer-form-error" />
      <div className="flex justify-end gap-2">
        <Button variant="outline" onClick={() => onOpenChange(false)} data-testid="customer-cancel-button">Cancel</Button>
        <Button onClick={save} disabled={busy || !form.name.trim() || !form.category} data-testid="customer-save-button">
          {busy ? <Spinner /> : null} Save customer
        </Button>
      </div>
    </Modal>
  );
}
