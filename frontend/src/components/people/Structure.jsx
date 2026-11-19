import { useState } from "react";
import { Pencil, Plus, Trash2 } from "lucide-react";
import { api } from "@/lib/api";
import { useApi, useRegions, useRun } from "@/lib/hooks";
import { useSession } from "@/lib/auth";
import { HEX } from "@/lib/fmt";
import { MapCanvas } from "@/lib/maps";
import { DemoBadge, Empty, ErrorBox, Field, Loading, Modal, Select, Spinner } from "@/components/common";
import { MultiSelect } from "@/components/MultiSelect";
import { Button } from "@/components/ui/button";

const canWrite = (s) => ["super_admin", "admin"].includes(s.user.role);

/** Generic list + create/edit dialog for Branches, Departments, Regions and Geofences. */
function CrudList({ title, path, columns, fields, testId, writable, toBody, deletable = true, extra }) {
  const q = useApi(path);
  const { busy, run } = useRun();
  const [edit, setEdit] = useState(null);
  const [form, setForm] = useState({});
  const open = (item) => {
    setEdit(item || {});
    setForm(Object.fromEntries(fields.map((f) => [f.key, item?.[f.key] ?? f.default ?? (f.multi ? [] : "")])));
  };
  const save = () =>
    run("save", () => api(edit.id ? `${path}/${edit.id}` : path, { method: edit.id ? "PATCH" : "POST", body: toBody ? toBody(form) : form }), edit.id ? `${title.slice(0, -1)} updated` : `${title.slice(0, -1)} created`)
      .then(() => setEdit(null))
      .catch(() => null);
  const items = q.data?.items || [];
  return (
    <div className="space-y-4" data-testid={testId}>
      {extra ? extra(items) : null}
      <div className="fp-card overflow-x-auto">
        <div className="flex items-center justify-between border-b border-border px-5 py-3">
          <h2 className="text-sm font-semibold">{title} ({items.length})</h2>
          {writable ? <Button size="sm" onClick={() => open(null)} data-testid={`${testId}-add-button`}><Plus className="h-4 w-4" /> Add</Button> : null}
        </div>
        <ErrorBox error={q.error} />
        {q.isLoading ? <Loading rows={3} /> : !items.length ? <Empty title={`No ${title.toLowerCase()} yet`} /> : (
          <table className="w-full">
            <thead><tr>{columns.map(([, h]) => <th key={h} className="fp-th">{h}</th>)}<th className="fp-th" /></tr></thead>
            <tbody className="divide-y divide-border">
              {items.map((it) => (
                <tr key={it.id} data-testid={`${testId}-row-${it.id}`}>
                  {columns.map(([k, h, fmt]) => <td key={h} className="fp-td">{fmt ? fmt(it) : it[k] ?? "—"}</td>)}
                  <td className="fp-td text-right whitespace-nowrap">
                    {writable ? <Button size="icon" variant="ghost" className="h-8 w-8" aria-label="Edit" onClick={() => open(it)} data-testid={`${testId}-edit-${it.id}`}><Pencil className="h-3.5 w-3.5" /></Button> : null}
                    {writable && deletable ? <Button size="icon" variant="ghost" className="h-8 w-8" aria-label="Delete" disabled={!!busy} onClick={() => run("del", () => api(`${path}/${it.id}`, { method: "DELETE" }), "Deleted").catch(() => null)} data-testid={`${testId}-delete-${it.id}`}><Trash2 className="h-3.5 w-3.5" /></Button> : null}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
      <Modal open={!!edit} onOpenChange={(o) => !o && setEdit(null)} title={`${edit?.id ? "Edit" : "Add"} ${title.slice(0, -1).toLowerCase()}`} testId={`${testId}-dialog`}
        footer={<Button onClick={save} disabled={!!busy || fields.some((f) => f.required && !String(form[f.key] ?? "").trim())} data-testid={`${testId}-save-button`}>{busy ? <Spinner /> : null} Save</Button>}>
        <div className="grid grid-cols-2 gap-4">
          {fields.map((f) => (
            <Field key={f.key} label={f.label} htmlFor={`${testId}-${f.key}`} className={f.wide ? "col-span-2" : ""}>
              {f.options ? (
                f.multi ? (
                  <MultiSelect id={`${testId}-${f.key}`} testId={`${testId}-${f.key}-input`} value={form[f.key] || []} onChange={(v) => setForm((x) => ({ ...x, [f.key]: v }))} options={f.options} />
                ) : (
                  <Select id={`${testId}-${f.key}`} data-testid={`${testId}-${f.key}-input`} value={form[f.key]} onChange={(v) => setForm((x) => ({ ...x, [f.key]: v }))} options={f.options} placeholder={f.placeholder ?? "None"} />
                )
              ) : (
                <input id={`${testId}-${f.key}`} type={f.type || "text"} step="any" className="fp-input" value={form[f.key] ?? ""} onChange={(e) => setForm((x) => ({ ...x, [f.key]: e.target.value }))} data-testid={`${testId}-${f.key}-input`} />
              )}
            </Field>
          ))}
        </div>
      </Modal>
    </div>
  );
}

export function Branches() {
  const s = useSession();
  const fences = useApi("/geofences");
  const offices = (fences.data?.items || []).filter((g) => g.type === "office").map((g) => [g.id, g.name]);
  const fName = Object.fromEntries((fences.data?.items || []).map((g) => [g.id, g.name]));
  return (
    <CrudList title="Branches" path="/org/branches" testId="branches" writable={canWrite(s)}
      columns={[["name", "Name"], ["city", "City"], ["address", "Address"], ["geofence_id", "Office geofence", (b) => fName[b.geofence_id] || "—"]]}
      fields={[{ key: "name", label: "Name", required: true }, { key: "city", label: "City" }, { key: "address", label: "Address", wide: true }, { key: "geofence_id", label: "Linked office geofence", options: offices, wide: true }]}
      toBody={(f) => ({ ...f, geofence_id: f.geofence_id || null })} />
  );
}

export function Departments() {
  const s = useSession();
  return <CrudList title="Departments" path="/org/departments" testId="departments" writable={canWrite(s)} columns={[["name", "Name"]]} fields={[{ key: "name", label: "Name", required: true, wide: true }]} />;
}

export function Regions() {
  const s = useSession();
  return (
    <CrudList title="Regions" path="/regions" testId="regions" writable={s.capabilities.manage_regions} deletable={false}
      columns={[["name", "Name"], ["description", "Description"], ["supervisor_count", "Supervisors"], ["employee_count", "Employees"], ["regional_managers", "Regional managers", (r) => (r.regional_managers || []).map((m) => m.name).join(", ") || "—"]]}
      fields={[{ key: "name", label: "Name", required: true }, { key: "description", label: "Description" }]}
      toBody={(f) => ({ name: f.name, description: f.description })} />
  );
}

const fenceColor = (g) => (g.type === "work_area" ? HEX.info : "#2B4232");
function fenceMap(items) {
  return (
    <div className="fp-card h-[320px] p-2">
      <MapCanvas circles={items.map((g) => ({ id: g.id, lat: g.lat, lng: g.lng, radius: g.radius_m, color: fenceColor(g) }))} markers={items.map((g) => ({ id: g.id, lat: g.lat, lng: g.lng, title: g.name, color: fenceColor(g) }))} testId="geofences-map" />
    </div>
  );
}
function fenceName(g) {
  return (
    <span className="flex items-center gap-2 font-semibold">
      {g.name} <DemoBadge show={g.is_demo} />
    </span>
  );
}

export function Geofences() {
  const s = useSession();
  const regions = useRegions();
  const rOpts = (regions.data?.items || []).map((r) => [r.id, r.name]);
  return (
    <CrudList title="Geofences" path="/geofences" testId="geofences" writable={canWrite(s)}
      extra={fenceMap}
      columns={[["name", "Name", fenceName], ["type_label", "Type"], ["lat", "Centre", (g) => `${g.lat}, ${g.lng}`], ["radius_m", "Radius (m)"], ["region_ids", "Regions", (g) => (g.region_ids || []).map((id) => rOpts.find(([v]) => v === id)?.[1]).filter(Boolean).join(", ") || "—"]]}
      fields={[
        { key: "name", label: "Name", required: true, wide: true },
        { key: "type", label: "Type", options: [["office", "Office"], ["site", "Site"], ["work_area", "Work area"]], default: "site", placeholder: undefined },
        { key: "radius_m", label: "Radius (m)", type: "number", default: 150 },
        { key: "lat", label: "Latitude", type: "number", required: true },
        { key: "lng", label: "Longitude", type: "number", required: true },
        { key: "address", label: "Address", wide: true },
        { key: "region_ids", label: "Regions (work areas)", options: rOpts, multi: true, wide: true },
      ]}
      toBody={(f) => ({ name: f.name, type: f.type || "site", lat: parseFloat(f.lat), lng: parseFloat(f.lng), radius_m: Number(f.radius_m) || null, address: f.address || null, region_ids: f.type === "work_area" ? f.region_ids || [] : [], assigned_user_ids: [] })} />
  );
}
