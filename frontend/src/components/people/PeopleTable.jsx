import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { FileUp, MoreHorizontal, Plus, Search } from "lucide-react";
import { api, qs } from "@/lib/api";
import { useApi, useBranches, useDepartments, useFilters, useRun, useSupervisorScope } from "@/lib/hooks";
import { useSession } from "@/lib/auth";
import { Chip, DemoBadge, Empty, ErrorBox, Loading, Modal, Select, Spinner } from "@/components/common";
import { FocusNotice, ScopeFilters } from "@/components/filters";
import { PersonDialog, ReassignDialog, TempPassword } from "@/components/people/PersonDialogs";
import { ImportDialog } from "@/components/ImportDialog";
import { Button } from "@/components/ui/button";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuSeparator, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";

const ROLES = [["admin", "Admin"], ["regional_manager", "Regional Manager"], ["supervisor", "Supervisor"], ["field_employee", "Field Employee"], ["super_admin", "Super Admin"]];

function RowMenu({ u, onAction }) {
  const [open, setOpen] = useState(false);
  const d = useApi(open ? `/users/${u.id}` : null);
  const can = d.data?.can || {};
  return (
    <DropdownMenu open={open} onOpenChange={setOpen}>
      <DropdownMenuTrigger asChild>
        <Button size="icon" variant="ghost" className="h-8 w-8" aria-label={`Actions for ${u.name}`} data-testid={`person-actions-${u.id}`}><MoreHorizontal className="h-4 w-4" /></Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-48">
        {u.role === "field_employee" ? <DropdownMenuItem onClick={() => onAction("360", u)} data-testid={`person-open-360-${u.id}`}>Open 360 page</DropdownMenuItem> : null}
        <DropdownMenuItem disabled={!can.edit} onClick={() => onAction("edit", d.data)} data-testid={`person-edit-${u.id}`}>Edit</DropdownMenuItem>
        {u.role === "field_employee" ? <DropdownMenuItem disabled={!can.reassign} onClick={() => onAction("reassign", d.data)} data-testid={`person-reassign-${u.id}`}>Reassign</DropdownMenuItem> : null}
        <DropdownMenuItem disabled={!can.reset_password} onClick={() => onAction("reset", d.data)} data-testid={`person-reset-${u.id}`}>Reset password</DropdownMenuItem>
        <DropdownMenuSeparator />
        {u.status === "active" ? (
          <DropdownMenuItem disabled={!can.deactivate} className="text-[var(--c-error)]" onClick={() => onAction("deactivate", d.data)} data-testid={`person-deactivate-${u.id}`}>Deactivate</DropdownMenuItem>
        ) : (
          <DropdownMenuItem disabled={!can.reactivate} onClick={() => onAction("reactivate", d.data)} data-testid={`person-reactivate-${u.id}`}>Reactivate</DropdownMenuItem>
        )}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

export function PeopleTable() {
  const s = useSession();
  const navigate = useNavigate();
  const f = useFilters({});
  const [text, setText] = useState(f.get("q"));
  const sup = useSupervisorScope(f.get("supervisor_id"));
  const q = useApi(`/users?${qs({ q: f.get("q"), role: f.get("role"), status: f.get("status"), region_id: f.get("region_id"), branch_id: f.get("branch_id"), department_id: f.get("department_id"), supervisor_id: sup, limit: 500 })}`);
  const branches = useBranches();
  const deps = useDepartments();
  const bName = Object.fromEntries((branches.data?.items || []).map((b) => [b.id, b.name]));
  const dName = Object.fromEntries((deps.data?.items || []).map((b) => [b.id, b.name]));
  const [dialog, setDialog] = useState(null);
  const [temp, setTemp] = useState(null);
  const [importOpen, setImportOpen] = useState(false);
  const { busy, run } = useRun();

  const onAction = (kind, u) => (kind === "360" ? navigate(`/people/${u.id}`) : setDialog({ kind, u }));
  const confirm = async () => {
    const { kind, u } = dialog;
    const path = kind === "reset" ? "reset-password" : kind;
    const msg = kind === "deactivate" ? "Deactivated. Their sessions were ended." : kind === "reactivate" ? "Reactivated" : "Password reset";
    try {
      const r = await run(kind, () => api(`/users/${u.id}/${path}`, { method: "POST" }), msg);
      setDialog(null);
      if (r?.temporary_password) setTemp({ name: u.name, password: r.temporary_password });
    } catch {
      /* toast shown */
    }
  };
  const items = q.data?.items || [];

  return (
    <div className="space-y-4" data-testid="people-table-section">
      <form className="flex flex-wrap items-center gap-2 rounded-xl border border-border bg-card p-2.5 shadow-sm" onSubmit={(e) => { e.preventDefault(); f.set({ q: text }); }}>
        <div className="relative w-[240px]">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
          <label htmlFor="people-search" className="sr-only">Search people</label>
          <input id="people-search" className="fp-input h-9 pl-9" placeholder="Name, email or code" value={text} onChange={(e) => setText(e.target.value)} onBlur={() => f.set({ q: text })} data-testid="people-search-input" />
        </div>
        <Select id="people-role" data-testid="people-role-filter" className="h-9 w-[160px]" value={f.get("role")} onChange={(v) => f.set({ role: v })} placeholder="All roles" options={ROLES} />
        <Select id="people-status" data-testid="people-status-filter" className="h-9 w-[130px]" value={f.get("status")} onChange={(v) => f.set({ status: v })} placeholder="Any status" options={[["active", "Active"], ["inactive", "Inactive"]]} />
        <ScopeFilters f={f} show={["supervisor", "region", "branch", "department"]} prefix="people" />
        <FocusNotice />
        <div className="ml-auto flex gap-2">
          {s.capabilities.add_user ? <Button type="button" variant="outline" onClick={() => setImportOpen(true)} data-testid="people-import-button"><FileUp className="h-4 w-4" /> Import</Button> : null}
          {s.capabilities.add_user ? <Button type="button" onClick={() => setDialog({ kind: "add" })} data-testid="people-add-button"><Plus className="h-4 w-4" /> Add person</Button> : null}
        </div>
      </form>
      <ErrorBox error={q.error} onRetry={q.refetch} />
      <div className="fp-card overflow-x-auto">
        {q.isLoading ? <Loading /> : !items.length ? <Empty title="No people match" /> : (
          <table className="w-full" data-testid="people-table">
            <thead><tr>{["Name", "Role", "Region", "Reports to", "Branch", "Department", "Status", ""].map((h, i) => <th key={i} className="fp-th">{h}</th>)}</tr></thead>
            <tbody className="divide-y divide-border">
              {items.map((u) => (
                <tr key={u.id} className="hover:bg-muted/40" data-testid={`person-row-${u.id}`}>
                  <td className="fp-td">
                    <button className="flex items-center gap-2 text-left font-semibold hover:underline" onClick={() => u.role === "field_employee" ? navigate(`/people/${u.id}`) : setDialog({ kind: "edit-load", u })} data-testid={`person-name-${u.id}`}>{u.name} <DemoBadge show={u.is_demo} /></button>
                    <span className="text-xs text-muted-foreground">{u.email} {u.employee_code ? `· ${u.employee_code}` : ""}</span>
                  </td>
                  <td className="fp-td">{u.role_label}</td>
                  <td className="fp-td">{(u.regions || []).map((r) => r.name).join(", ") || "—"}</td>
                  <td className="fp-td">{u.manager?.name || "—"}{u.additional_supervisors?.length ? <span className="block text-xs text-muted-foreground">+ {u.additional_supervisors.map((a) => a.name).join(", ")}</span> : null}</td>
                  <td className="fp-td" data-testid={`person-branch-${u.id}`}>{bName[u.branch_id] || "—"}</td>
                  <td className="fp-td" data-testid={`person-department-${u.id}`}>{dName[u.department_id] || "—"}</td>
                  <td className="fp-td"><Chip tone={u.status === "active" ? "success" : "neutral"} className="capitalize">{u.status}</Chip></td>
                  <td className="fp-td text-right"><RowMenu u={u} onAction={onAction} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
      <EditLoader dialog={dialog} setDialog={setDialog} />
      <PersonDialog open={dialog?.kind === "add" || dialog?.kind === "edit"} onOpenChange={(o) => !o && setDialog(null)} person={dialog?.kind === "edit" ? dialog.u : null} />
      <ReassignDialog open={dialog?.kind === "reassign"} onOpenChange={(o) => !o && setDialog(null)} person={dialog?.u} />
      <Modal open={["deactivate", "reactivate", "reset"].includes(dialog?.kind)} onOpenChange={(o) => !o && setDialog(null)} testId="person-confirm-dialog"
        title={dialog?.kind === "deactivate" ? `Deactivate ${dialog?.u?.name}?` : dialog?.kind === "reactivate" ? `Reactivate ${dialog?.u?.name}?` : `Reset ${dialog?.u?.name}'s password?`}
        description={dialog?.kind === "deactivate" ? "They will be signed out everywhere and can't sign in until reactivated." : dialog?.kind === "reset" ? "A new one-time temporary password is created and current sessions end." : "They can sign in again."}
        footer={<><Button variant="outline" onClick={() => setDialog(null)} data-testid="person-confirm-cancel">Cancel</Button><Button variant={dialog?.kind === "deactivate" ? "destructive" : "default"} onClick={confirm} disabled={!!busy} data-testid="person-confirm-button">{busy ? <Spinner /> : null} {dialog?.kind === "deactivate" ? "Deactivate" : dialog?.kind === "reactivate" ? "Reactivate" : "Reset password"}</Button></>} />
      <Modal open={!!temp} onOpenChange={(o) => !o && setTemp(null)} title="Password reset" testId="reset-password-result">{temp ? <TempPassword name={temp.name} password={temp.password} /> : null}</Modal>
      <ImportDialog open={importOpen} onOpenChange={setImportOpen} defaultKind="people" />
    </div>
  );
}

function EditLoader({ dialog, setDialog }) {
  const d = useApi(dialog?.kind === "edit-load" ? `/users/${dialog.u.id}` : null);
  const ready = dialog?.kind === "edit-load" && d.data;
  useEffect(() => {
    if (ready) setDialog({ kind: "edit", u: d.data });
  }, [ready, d.data, setDialog]);
  return null;
}
