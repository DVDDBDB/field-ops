import { useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, FileText, MapPin, Pencil, Phone, Plus, Trash2, Upload } from "lucide-react";
import { api, absUrl } from "@/lib/api";
import { useApi, useFilters, useRun } from "@/lib/hooks";
import { dayLabel } from "@/lib/fmt";
import { Card, Chip, DemoBadge, Empty, ErrorBox, Field, Kv, Loading, Modal, PageHeader, PriorityChip, Spinner, StatusChip } from "@/components/common";
import { CustomerDialog } from "@/components/CustomerDialog";
import { CustomerInsights } from "@/components/CustomerInsights";
import { Button } from "@/components/ui/button";

function ContactDialog({ open, onOpenChange, cid, contact }) {
  const [form, setForm] = useState({});
  const { busy, run } = useRun();
  const v = { name: "", designation: "", phone: "", email: "", ...(contact || {}), ...form };
  const close = (o) => { onOpenChange(o); if (!o) setForm({}); };
  const save = () =>
    run("save", () => api(contact ? `/customers/${cid}/contacts/${contact.id}` : `/customers/${cid}/contacts`, { method: contact ? "PATCH" : "POST", body: { name: v.name, designation: v.designation, phone: v.phone, email: v.email } }), contact ? "Contact updated" : "Contact added").then(() => close(false)).catch(() => null);
  return (
    <Modal open={open} onOpenChange={close} title={contact ? "Edit contact" : "Add contact"} testId="contact-dialog"
      footer={<Button onClick={save} disabled={!v.name.trim() || !!busy} data-testid="contact-save-button">{busy ? <Spinner /> : null} Save contact</Button>}>
      <div className="grid grid-cols-2 gap-4">
        {[["name", "Name"], ["designation", "Designation"], ["phone", "Phone"], ["email", "Email"]].map(([k, l]) => (
          <Field key={k} label={l} htmlFor={`contact-${k}`}>
            <input id={`contact-${k}`} className="fp-input" value={v[k]} onChange={(e) => setForm((f) => ({ ...f, [k]: e.target.value }))} data-testid={`contact-${k}-input`} />
          </Field>
        ))}
      </div>
    </Modal>
  );
}

function SiteDialog({ open, onOpenChange, cid }) {
  const [name, setName] = useState("");
  const [address, setAddress] = useState("");
  const { busy, run } = useRun();
  const save = () => run("site", () => api(`/customers/${cid}/sites`, { method: "POST", body: { name, address, lat: null, lng: null } }), "Site added").then(() => { onOpenChange(false); setName(""); setAddress(""); }).catch(() => null);
  return (
    <Modal open={open} onOpenChange={onOpenChange} title="Add site" testId="site-dialog" description="The map location is set from Google Places when the Maps key is configured."
      footer={<Button onClick={save} disabled={!address.trim() || !!busy} data-testid="site-save-button">Save site</Button>}>
      <Field label="Site name" htmlFor="site-name"><input id="site-name" className="fp-input" value={name} onChange={(e) => setName(e.target.value)} data-testid="site-name-input" /></Field>
      <Field label="Address" htmlFor="site-address"><input id="site-address" className="fp-input" value={address} onChange={(e) => setAddress(e.target.value)} data-testid="site-address-input" /></Field>
    </Modal>
  );
}

function VisitList({ items, onOpen, testId, empty }) {
  if (!items?.length) return <Empty title={empty} />;
  return (
    <ul className="divide-y divide-border" data-testid={testId}>
      {items.map((m) => (
        <li key={m.id}>
          <button onClick={() => onOpen(m.id)} className="flex w-full items-center gap-3 px-5 py-3 text-left hover:bg-muted/60" data-testid={`${testId}-${m.id}`}>
            <span className="w-28 shrink-0 text-xs font-semibold tabular-nums">{dayLabel(m.date)} {m.start_time}</span>
            <span className="min-w-0 flex-1 truncate text-sm">{m.purpose || m.site?.name} · {m.employee?.name || "Unassigned"}</span>
            <PriorityChip priority={m.priority} label={m.priority_label} />
            <StatusChip status={m.status} label={m.status_label} />
          </button>
        </li>
      ))}
    </ul>
  );
}

export default function CustomerDetail() {
  const { id } = useParams();
  const f = useFilters({});
  const q = useApi(`/customers/${id}`);
  const { busy, run } = useRun();
  const [edit, setEdit] = useState(false);
  const [contact, setContact] = useState(null);
  const [site, setSite] = useState(false);
  const fileRef = useRef(null);
  const c = q.data;
  if (q.isLoading) return <Loading rows={8} />;
  if (q.error) return <ErrorBox error={q.error} onRetry={q.refetch} />;
  const visits = [...(c.visits || [])].sort((a, b) => (b.date + b.start_time).localeCompare(a.date + a.start_time));
  const upload = (file) => {
    const form = new FormData();
    form.append("file", file);
    form.append("kind", "document");
    form.append("owner_type", "customer");
    form.append("owner_id", id);
    run("upload", () => api("/files", { method: "POST", form }), "Document uploaded").catch(() => null);
  };
  const open = (vid) => f.set({ visit: vid });

  return (
    <div data-testid="customer-detail-page">
      <Link to="/customers" className="mb-3 inline-flex items-center gap-1 text-sm font-medium text-muted-foreground hover:text-foreground" data-testid="customer-back-link"><ArrowLeft className="h-4 w-4" /> Customers</Link>
      <PageHeader
        title={<span className="flex items-center gap-3">{c.name} <DemoBadge show={c.is_demo} /></span>}
        subtitle={`${c.category} · ${c.region?.name || "No region"} · ${c.assigned_employee?.name || "Not assigned"}${c.assigned_supervisor ? ` / ${c.assigned_supervisor.name}` : ""}`}
        actions={c.can?.edit ? <Button variant="outline" onClick={() => setEdit(true)} data-testid="customer-edit-button"><Pencil className="h-4 w-4" /> Edit</Button> : null}
      >
        <div className="flex flex-wrap gap-2"><Chip tone={{ lead: "info", active: "success", on_hold: "warning", inactive: "neutral" }[c.status]}>{c.status_label}</Chip>{(c.tags || []).map((t) => <Chip key={t} plain>{t}</Chip>)}</div>
      </PageHeader>
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
        <div className="space-y-6 xl:col-span-2">
          <CustomerInsights cid={id} />
          <Card title="Upcoming meetings" bodyClass="p-0"><VisitList items={c.upcoming_meetings} onOpen={open} testId="customer-upcoming" empty="No upcoming meetings" /></Card>
          <Card title="Visit history" bodyClass="p-0"><VisitList items={visits} onOpen={open} testId="customer-visits" empty="No past visits" /></Card>
          <Card title="Open follow-ups" bodyClass="p-0" testId="customer-follow-ups">
            {!c.follow_ups?.length ? <Empty title="No open follow-ups" /> : (
              <ul className="divide-y divide-border">
                {c.follow_ups.map((fu) => (
                  <li key={fu.id} className="flex items-center justify-between gap-3 px-5 py-3 text-sm">
                    <span>{fu.remarks}<span className="block text-xs text-muted-foreground">{fu.responsible?.name}</span></span>
                    <span className={`text-xs font-semibold ${fu.overdue ? "text-[var(--c-error)]" : "text-muted-foreground"}`}>{fu.date} {fu.time} {fu.overdue ? "· Overdue" : ""}</span>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>
        <div className="space-y-6">
          <Card title="Sites" action={c.can?.edit ? <Button size="sm" variant="ghost" onClick={() => setSite(true)} data-testid="customer-add-site-button"><Plus className="h-4 w-4" /> Add</Button> : null} bodyClass="divide-y divide-border">
            {(c.sites || []).map((s) => (
              <div key={s.id} className="flex gap-3 px-5 py-3" data-testid={`customer-site-${s.id}`}>
                <MapPin className="mt-0.5 h-4 w-4 shrink-0 text-muted-foreground" />
                <div className="text-sm"><p className="font-semibold">{s.name}</p><p className="text-muted-foreground">{s.address}</p>
                  <p className="text-xs text-muted-foreground">{s.lat != null ? `${s.lat.toFixed(4)}, ${s.lng.toFixed(4)} · ${s.radius_m} m radius` : "No map location"}</p></div>
              </div>
            ))}
          </Card>
          <Card title="Contacts" action={c.can?.edit ? <Button size="sm" variant="ghost" onClick={() => setContact({})} data-testid="customer-add-contact-button"><Plus className="h-4 w-4" /> Add</Button> : null} bodyClass="divide-y divide-border" testId="customer-contacts">
            {!c.contacts?.length ? <Empty title="No contacts" /> : c.contacts.map((ct) => (
              <div key={ct.id} className="group flex items-start gap-3 px-5 py-3" data-testid={`customer-contact-${ct.id}`}>
                <div className="min-w-0 flex-1 text-sm"><p className="font-semibold">{ct.name}</p><p className="text-muted-foreground">{ct.designation}</p>
                  {ct.phone ? <p className="flex items-center gap-1 text-xs text-muted-foreground"><Phone className="h-3 w-3" /> {ct.phone}</p> : null}</div>
                {c.can?.edit ? (
                  <div className="flex opacity-0 transition-opacity group-hover:opacity-100 focus-within:opacity-100">
                    <Button size="icon" variant="ghost" className="h-8 w-8" aria-label="Edit contact" onClick={() => setContact(ct)} data-testid={`contact-edit-${ct.id}`}><Pencil className="h-3.5 w-3.5" /></Button>
                    <Button size="icon" variant="ghost" className="h-8 w-8" aria-label="Delete contact" disabled={!!busy} onClick={() => run("del", () => api(`/customers/${id}/contacts/${ct.id}`, { method: "DELETE" }), "Contact removed").catch(() => null)} data-testid={`contact-delete-${ct.id}`}><Trash2 className="h-3.5 w-3.5" /></Button>
                  </div>
                ) : null}
              </div>
            ))}
          </Card>
          <Card title="Documents" testId="customer-documents" action={c.can?.edit ? (
            <>
              <input ref={fileRef} type="file" className="hidden" onChange={(e) => e.target.files?.[0] && upload(e.target.files[0])} data-testid="customer-document-input" aria-label="Upload document" />
              <Button size="sm" variant="ghost" onClick={() => fileRef.current?.click()} disabled={busy === "upload"} data-testid="customer-upload-document-button">{busy === "upload" ? <Spinner /> : <Upload className="h-4 w-4" />} Upload</Button>
            </>
          ) : null} bodyClass="divide-y divide-border">
            {!c.documents?.length ? <Empty title="No documents" /> : c.documents.map((d) => (
              <a key={d.id} href={absUrl(d.url)} target="_blank" rel="noreferrer" className="flex items-center gap-3 px-5 py-3 text-sm hover:bg-muted/60"><FileText className="h-4 w-4 text-muted-foreground" /><span className="flex-1 truncate">{d.name}</span><span className="text-xs text-muted-foreground">{d.size_label}</span></a>
            ))}
          </Card>
          {c.notes ? <Card title="Notes"><Kv label="Notes">{c.notes}</Kv></Card> : null}
        </div>
      </div>
      <CustomerDialog open={edit} onOpenChange={setEdit} customer={c} />
      <ContactDialog open={!!contact} onOpenChange={(o) => !o && setContact(null)} cid={id} contact={contact?.id ? contact : null} />
      <SiteDialog open={site} onOpenChange={setSite} cid={id} />
    </div>
  );
}
