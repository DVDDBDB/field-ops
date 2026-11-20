import { useEffect, useState } from "react";
import { ArrowDown, ArrowUp, GripVertical, Plus, Trash2 } from "lucide-react";
import { api } from "@/lib/api";
import { useApi, useBranches, useRun } from "@/lib/hooks";
import { dayLabel } from "@/lib/fmt";
import { Banner, Card, Chip, DemoBadge, Empty, Field, Loading, Modal, Select, Spinner } from "@/components/common";
import { MultiSelect } from "@/components/MultiSelect";
import { Button } from "@/components/ui/button";
import { Switch } from "@/components/ui/switch";

const save = (run, key, fn, msg) => run(key, fn, msg).then(() => true, () => false);

export function LeaveTypes({ editable }) {
  const q = useApi("/leave-types");
  const { busy, run } = useRun();
  const [n, setN] = useState({ name: "", quota: "" });
  const patch = (t, body) => save(run, t.id, () => api(`/leave-types/${t.id}`, { method: "PATCH", body: { name: t.name, quota: t.quota, active: t.active, ...body } }), "Leave type saved");
  return (
    <Card title="Leave types" testId="settings-leave-types">
      {q.isLoading ? <Loading rows={3} /> : (
        <div className="space-y-2">
          {(q.data?.items || []).map((t) => (
            <div key={t.id} className="grid grid-cols-[1fr_120px_auto] items-center gap-3 rounded-lg border border-border px-3 py-2" data-testid={`leave-type-${t.key}`}>
              <input aria-label="Name" className="fp-input h-9" defaultValue={t.name} disabled={!editable} onBlur={(e) => e.target.value.trim() && e.target.value !== t.name && patch(t, { name: e.target.value.trim() })} data-testid={`leave-type-name-${t.key}`} />
              <input aria-label="Quota per year" type="number" min={0} placeholder="No limit" className="fp-input h-9" defaultValue={t.quota ?? ""} disabled={!editable} onBlur={(e) => String(t.quota ?? "") !== e.target.value && patch(t, { quota: e.target.value === "" ? null : Number(e.target.value) })} data-testid={`leave-type-quota-${t.key}`} />
              <label className="flex items-center gap-2 text-xs font-semibold text-muted-foreground"><Switch checked={t.active} disabled={!editable || busy === t.id} onCheckedChange={(v) => patch(t, { active: v })} data-testid={`leave-type-active-${t.key}`} /> {t.active ? "Active" : "Inactive"}</label>
            </div>
          ))}
        </div>
      )}
      {editable ? (
        <form className="mt-4 flex gap-2" onSubmit={async (e) => { e.preventDefault(); if (await save(run, "add", () => api("/leave-types", { method: "POST", body: { name: n.name, quota: n.quota === "" ? null : Number(n.quota) } }), "Leave type added")) setN({ name: "", quota: "" }); }}>
          <input aria-label="New leave type" className="fp-input" placeholder="New leave type" value={n.name} onChange={(e) => setN({ ...n, name: e.target.value })} data-testid="leave-type-new-name" />
          <input aria-label="Quota" type="number" min={0} className="fp-input w-[140px]" placeholder="Quota / year" value={n.quota} onChange={(e) => setN({ ...n, quota: e.target.value })} data-testid="leave-type-new-quota" />
          <Button type="submit" disabled={!n.name.trim() || !!busy} data-testid="leave-type-add-button"><Plus className="h-4 w-4" /> Add</Button>
        </form>
      ) : null}
    </Card>
  );
}

export function Holidays({ editable }) {
  const q = useApi("/holidays");
  const branches = useBranches();
  const bOpts = (branches.data?.items || []).map((b) => [b.id, b.name]);
  const { busy, run } = useRun();
  const [h, setH] = useState({ name: "", date: "", branch_ids: [] });
  return (
    <Card title="Holidays" testId="settings-holidays">
      {q.isLoading ? <Loading rows={3} /> : !q.data?.items?.length ? <Empty title="No holidays yet" /> : (
        <ul className="divide-y divide-border">
          {q.data.items.map((x) => (
            <li key={x.id} className="flex items-center gap-3 py-2.5 text-sm" data-testid={`holiday-${x.id}`}>
              <span className="w-32 font-semibold tabular-nums">{dayLabel(x.date)}</span>
              <span className="flex-1">{x.name} <DemoBadge show={x.is_demo} /></span>
              <span className="text-xs text-muted-foreground">{x.branch_ids?.length ? bOpts.filter(([id]) => x.branch_ids.includes(id)).map(([, l]) => l).join(", ") : "All branches"}</span>
              {editable ? <Button size="icon" variant="ghost" className="h-8 w-8" aria-label="Delete holiday" onClick={() => save(run, "del", () => api(`/holidays/${x.id}`, { method: "DELETE" }), "Holiday removed")} data-testid={`holiday-delete-${x.id}`}><Trash2 className="h-3.5 w-3.5" /></Button> : null}
            </li>
          ))}
        </ul>
      )}
      {editable ? (
        <form className="mt-4 grid grid-cols-[1fr_160px_200px_auto] gap-2" onSubmit={async (e) => { e.preventDefault(); if (await save(run, "add", () => api("/holidays", { method: "POST", body: h }), "Holiday added")) setH({ name: "", date: "", branch_ids: [] }); }}>
          <input aria-label="Holiday name" className="fp-input" placeholder="Holiday name" value={h.name} onChange={(e) => setH({ ...h, name: e.target.value })} data-testid="holiday-name-input" />
          <input aria-label="Holiday date" type="date" className="fp-input" value={h.date} onChange={(e) => setH({ ...h, date: e.target.value })} data-testid="holiday-date-input" />
          <MultiSelect id="holiday-branches" testId="holiday-branches" value={h.branch_ids} onChange={(v) => setH({ ...h, branch_ids: v })} options={bOpts} placeholder="All branches" />
          <Button type="submit" disabled={!h.name.trim() || !h.date || !!busy} data-testid="holiday-add-button"><Plus className="h-4 w-4" /> Add</Button>
        </form>
      ) : null}
    </Card>
  );
}

const FIELD_TYPES = [["short_text", "Short text"], ["long_text", "Long text"], ["number", "Number"], ["dropdown", "Dropdown"], ["multi_select", "Multi-select"], ["checkbox", "Checkbox"], ["date", "Date"], ["photo", "Photo"], ["signature", "Signature"]];
const hasOptions = (t) => t === "dropdown" || t === "multi_select";

function FormBuilder({ form, onClose }) {
  const { busy, run } = useRun();
  const [name, setName] = useState(form?.name || "");
  const [fields, setFields] = useState(form?.fields || []);
  const [drag, setDrag] = useState(null);
  const set = (i, p) => setFields((fs) => fs.map((f, j) => (j === i ? { ...f, ...p } : f)));
  const move = (from, to) => setFields((fs) => { const n = [...fs]; const [x] = n.splice(from, 1); n.splice(to, 0, x); return n; });
  const publish = async () => {
    const body = { name, fields: fields.map((f) => ({ ...f, options: hasOptions(f.type) ? f.options : [] })) };
    if (await save(run, "pub", () => api(form?.id ? `/forms/${form.id}` : "/forms", { method: form?.id ? "PUT" : "POST", body }), form?.id ? "Published a new version" : "Form created (version 1)")) onClose();
  };
  return (
    <Modal open onOpenChange={(o) => !o && onClose()} title={form?.id ? `Edit form · version ${form.version}` : "New form"} description={form?.id ? `Publishing creates version ${Math.max(...(form.versions || [1])) + 1}. Past reports keep the version they used.` : undefined} className="sm:max-w-3xl" testId="form-builder-dialog"
      footer={<Button onClick={publish} disabled={!name.trim() || !fields.length || fields.some((f) => !f.label.trim()) || !!busy} data-testid="form-builder-publish">{busy ? <Spinner /> : null} Publish</Button>}>
      <Field label="Form name" htmlFor="form-name"><input id="form-name" className="fp-input" value={name} onChange={(e) => setName(e.target.value)} data-testid="form-builder-name" /></Field>
      <ol className="space-y-2" data-testid="form-builder-fields">
        {fields.map((f, i) => (
          <li key={f.id || i} draggable onDragStart={() => setDrag(i)} onDragOver={(e) => e.preventDefault()} onDrop={() => { if (drag !== null && drag !== i) move(drag, i); setDrag(null); }}
            className="rounded-xl border border-border bg-card p-3" data-testid={`form-field-${i}`}>
            <div className="grid grid-cols-[20px_1fr_160px_auto_auto] items-center gap-2">
              <GripVertical className="h-4 w-4 cursor-grab text-muted-foreground" aria-hidden="true" />
              <input aria-label="Field label" className="fp-input h-9" placeholder="Label" value={f.label} onChange={(e) => set(i, { label: e.target.value })} data-testid={`form-field-label-${i}`} />
              <Select aria-label="Field type" className="h-9" value={f.type} onChange={(v) => set(i, { type: v })} options={FIELD_TYPES} data-testid={`form-field-type-${i}`} />
              <label className="flex items-center gap-1.5 text-xs font-semibold"><Switch checked={!!f.required} onCheckedChange={(v) => set(i, { required: v })} data-testid={`form-field-required-${i}`} /> Required</label>
              <div className="flex">
                <Button size="icon" variant="ghost" className="h-8 w-8" aria-label="Move up" disabled={i === 0} onClick={() => move(i, i - 1)}><ArrowUp className="h-3.5 w-3.5" /></Button>
                <Button size="icon" variant="ghost" className="h-8 w-8" aria-label="Move down" disabled={i === fields.length - 1} onClick={() => move(i, i + 1)}><ArrowDown className="h-3.5 w-3.5" /></Button>
                <Button size="icon" variant="ghost" className="h-8 w-8" aria-label="Remove field" onClick={() => setFields((fs) => fs.filter((_, j) => j !== i))} data-testid={`form-field-remove-${i}`}><Trash2 className="h-3.5 w-3.5" /></Button>
              </div>
            </div>
            {hasOptions(f.type) ? <input aria-label="Options" className="fp-input mt-2 h-9" placeholder="Options, comma separated" value={(f.options || []).join(", ")} onChange={(e) => set(i, { options: e.target.value.split(",").map((o) => o.trim()).filter(Boolean) })} data-testid={`form-field-options-${i}`} /> : null}
          </li>
        ))}
      </ol>
      <Button variant="outline" onClick={() => setFields((fs) => [...fs, { label: "", type: "short_text", required: false, options: [] }])} data-testid="form-builder-add-field"><Plus className="h-4 w-4" /> Add field</Button>
    </Modal>
  );
}

export function TaskTypesForms({ editable }) {
  const tt = useApi("/task-types");
  const forms = useApi("/forms");
  const { busy, run } = useRun();
  const [edit, setEdit] = useState(null);
  const [n, setN] = useState({ name: "", colour: "#2F5E8C", default_duration: 30, form_id: "" });
  const fOpts = (forms.data?.items || []).map((f) => [f.id, `${f.name} (v${f.version})`]);
  // PATCH replaces the whole task type, so always send every field.
  const patch = (t, body) => save(run, t.id, () => api(`/task-types/${t.id}`, { method: "PATCH", body: { name: t.name, colour: t.colour, default_duration: t.default_duration, form_id: t.form_id, active: t.active, ...body } }), "Task type saved");
  return (
    <div className="space-y-6">
      <Card title="Task types" testId="settings-task-types">
        {tt.isLoading ? <Loading rows={3} /> : (
          <div className="space-y-2">
            {(tt.data?.items || []).map((t) => (
              <div key={t.id} className="grid grid-cols-[36px_1fr_110px_220px_auto] items-center gap-2 rounded-lg border border-border px-3 py-2" data-testid={`task-type-${t.id}`}>
                <input type="color" aria-label="Colour" defaultValue={t.colour} disabled={!editable} onBlur={(e) => e.target.value !== t.colour && patch(t, { colour: e.target.value })} className="h-8 w-8 cursor-pointer rounded border-0 bg-transparent" />
                <input aria-label="Name" className="fp-input h-9" defaultValue={t.name} disabled={!editable} onBlur={(e) => e.target.value.trim() && e.target.value !== t.name && patch(t, { name: e.target.value.trim() })} data-testid={`task-type-name-${t.id}`} />
                <input aria-label="Default duration (min)" type="number" min={5} className="fp-input h-9" defaultValue={t.default_duration} disabled={!editable} onBlur={(e) => Number(e.target.value) !== t.default_duration && patch(t, { default_duration: Number(e.target.value) })} />
                <Select aria-label="Form" className="h-9" value={t.form_id || ""} disabled={!editable} onChange={(v) => patch(t, { form_id: v || null })} placeholder="No custom form" options={fOpts} data-testid={`task-type-form-${t.id}`} />
                <span className="flex items-center gap-1">{t.is_default ? <Chip plain>Default</Chip> : null}{editable && !t.is_default ? <Switch checked={t.active} onCheckedChange={(v) => patch(t, { active: v })} aria-label="Active" /> : null}</span>
              </div>
            ))}
          </div>
        )}
        {editable ? (
          <form className="mt-4 grid grid-cols-[36px_1fr_110px_220px_auto] gap-2" onSubmit={async (e) => { e.preventDefault(); if (await save(run, "add", () => api("/task-types", { method: "POST", body: { ...n, default_duration: Number(n.default_duration), form_id: n.form_id || null } }), "Task type added")) setN({ ...n, name: "" }); }}>
            <input type="color" aria-label="Colour" value={n.colour} onChange={(e) => setN({ ...n, colour: e.target.value })} className="h-9 w-9 rounded border-0 bg-transparent" />
            <input aria-label="New task type" className="fp-input" placeholder="New task type" value={n.name} onChange={(e) => setN({ ...n, name: e.target.value })} data-testid="task-type-new-name" />
            <input aria-label="Default duration" type="number" className="fp-input" value={n.default_duration} onChange={(e) => setN({ ...n, default_duration: e.target.value })} />
            <Select aria-label="Form" value={n.form_id} onChange={(v) => setN({ ...n, form_id: v })} placeholder="No custom form" options={fOpts} data-testid="task-type-new-form" />
            <Button type="submit" disabled={!n.name.trim() || !!busy} data-testid="task-type-add-button"><Plus className="h-4 w-4" /> Add</Button>
          </form>
        ) : null}
      </Card>
      <Card title="Custom forms" testId="settings-forms" action={editable ? <Button size="sm" onClick={() => setEdit({})} data-testid="form-new-button"><Plus className="h-4 w-4" /> New form</Button> : null}>
        {!forms.data?.items?.length ? <Empty title="No custom forms yet" /> : (
          <ul className="divide-y divide-border">
            {forms.data.items.map((f) => (
              <li key={f.id} className="flex items-center gap-3 py-3" data-testid={`form-${f.id}`}>
                <div className="flex-1"><p className="text-sm font-semibold">{f.name}</p><p className="text-xs text-muted-foreground">{f.fields.length} fields · current version {f.version}</p></div>
                <span className="text-xs text-muted-foreground" data-testid={`form-versions-${f.id}`}>History: {(f.versions || []).map((v) => `v${v}`).join(", ")}</span>
                {editable ? <Button size="sm" variant="outline" onClick={() => setEdit(f)} data-testid={`form-edit-${f.id}`}>Edit</Button> : null}
              </li>
            ))}
          </ul>
        )}
      </Card>
      {edit ? <FormBuilder form={edit.id ? edit : null} onClose={() => setEdit(null)} /> : null}
    </div>
  );
}

export function Integrations({ editable }) {
  const q = useApi("/integrations");
  const { busy, run } = useRun();
  const [w, setW] = useState({ phone_number_id: "", waba_id: "", access_token: "", templates: {} });
  const [test, setTest] = useState(null);
  const d = q.data;
  useEffect(() => { if (d) setW({ phone_number_id: d.whatsapp.phone_number_id || "", waba_id: d.whatsapp.waba_id || "", access_token: "", templates: d.whatsapp.templates || {} }); }, [d]);
  if (!d) return <Loading rows={4} />;
  const wa = d.whatsapp;
  const doTest = async () => { setTest(null); try { setTest(await api("/integrations/whatsapp/test", { method: "POST" })); } catch (e) { setTest({ ok: false, message: e.message }); } q.refetch(); };
  return (
    <div className="space-y-6">
      <Card title="WhatsApp Business" testId="settings-whatsapp" action={<Chip tone={wa.connected ? "success" : "neutral"} data-testid="whatsapp-status">{wa.connected ? "Connected" : "Not connected"}</Chip>}>
        {!wa.connected ? <div className="mb-4"><Banner tone="warning" testId="whatsapp-not-connected">WhatsApp not connected — add your WhatsApp Business details in Settings</Banner></div> : null}
        <fieldset disabled={!editable} className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <Field label="Phone Number ID" htmlFor="wa-phone"><input id="wa-phone" className="fp-input" value={w.phone_number_id} onChange={(e) => setW({ ...w, phone_number_id: e.target.value })} data-testid="whatsapp-phone-id-input" /></Field>
          <Field label="WABA ID" htmlFor="wa-waba"><input id="wa-waba" className="fp-input" value={w.waba_id} onChange={(e) => setW({ ...w, waba_id: e.target.value })} data-testid="whatsapp-waba-id-input" /></Field>
          <Field label="Access token" htmlFor="wa-token" hint={wa.access_token ? `Saved: ${wa.access_token} — leave blank to keep it` : undefined} className="md:col-span-2">
            <input id="wa-token" type="password" autoComplete="off" className="fp-input" value={w.access_token} onChange={(e) => setW({ ...w, access_token: e.target.value })} placeholder={wa.access_token || "Paste the permanent access token"} data-testid="whatsapp-token-input" />
          </Field>
          {d.whatsapp_categories.map((c) => (
            <Field key={c} label={`Template name · ${c.replace("_", "-")}`} htmlFor={`wa-tpl-${c}`}>
              <input id={`wa-tpl-${c}`} className="fp-input" value={w.templates[c] || ""} onChange={(e) => setW({ ...w, templates: { ...w.templates, [c]: e.target.value } })} data-testid={`whatsapp-template-${c}`} />
            </Field>
          ))}
        </fieldset>
        {test ? <div className="mt-4"><Banner tone={test.ok ? "success" : "error"} testId="whatsapp-test-result">{test.message || (test.ok ? "Connection works" : "Connection failed")}</Banner></div> : null}
        {editable ? (
          <div className="mt-5 flex flex-wrap justify-end gap-2">
            {wa.phone_number_id ? <Button variant="ghost" onClick={() => save(run, "del", () => api("/integrations/whatsapp", { method: "DELETE" }), "WhatsApp disconnected")} data-testid="whatsapp-disconnect">Disconnect</Button> : null}
            <Button variant="outline" onClick={doTest} disabled={!wa.phone_number_id || !!busy} data-testid="whatsapp-test-button">Test connection</Button>
            <Button onClick={() => save(run, "save", () => api("/integrations/whatsapp", { method: "PUT", body: { ...w, access_token: w.access_token || null } }), "WhatsApp details saved").then((ok) => ok && setW((x) => ({ ...x, access_token: "" })))} disabled={!w.phone_number_id.trim() || !!busy} data-testid="whatsapp-save-button">{busy === "save" ? <Spinner /> : null} Save</Button>
          </div>
        ) : null}
      </Card>
      <Card title="Google Calendar" testId="settings-google-calendar" action={<Chip tone={d.google_calendar.configured ? "success" : "neutral"} data-testid="google-calendar-status">{d.google_calendar.configured ? "Configured" : "Not configured"}</Chip>}>
        <p className="text-sm">{d.google_calendar.configured ? `${d.google_calendar.connected_users} user(s) connected. Each user connects from their profile menu.` : "Google Calendar isn't set up yet. Users will see “Google Calendar isn't set up yet — ask your admin”."}</p>
        <details className="mt-3 text-sm" data-testid="google-calendar-setup-notes">
          <summary className="cursor-pointer font-semibold text-primary">Setup notes</summary>
          <ol className="mt-2 list-decimal space-y-1 pl-5 text-muted-foreground">
            <li>Create an OAuth client (Web application) in Google Cloud and enable the Google Calendar API.</li>
            <li>Add the redirect URI <code className="text-xs">{process.env.REACT_APP_BACKEND_URL}/api/integrations/google-calendar/callback</code>.</li>
            <li>Set GOOGLE_OAUTH_CLIENT_ID, GOOGLE_OAUTH_CLIENT_SECRET and GOOGLE_OAUTH_REDIRECT_URI on the backend (see /app/memory/google_calendar_setup.md).</li>
          </ol>
        </details>
      </Card>
    </div>
  );
}
