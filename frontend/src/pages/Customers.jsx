import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { FileUp, MapPinOff, Plus, Search } from "lucide-react";
import { qs } from "@/lib/api";
import { useApi, useEmployees, useFilters, useRegions, useSupervisorScope, useTeamFilter } from "@/lib/hooks";
import { Chip, DemoBadge, Empty, ErrorBox, Loading, PageHeader, Select } from "@/components/common";
import { FocusNotice } from "@/components/filters";
import { CustomerDialog } from "@/components/CustomerDialog";
import { ImportDialog } from "@/components/ImportDialog";
import { Button } from "@/components/ui/button";

const STATUS_TONE = { lead: "info", active: "success", on_hold: "warning", inactive: "neutral" };

export default function Customers() {
  const navigate = useNavigate();
  const f = useFilters({});
  const [text, setText] = useState(f.get("q"));
  const [createOpen, setCreateOpen] = useState(false);
  const [importOpen, setImportOpen] = useState(false);
  const meta = useApi("/customers/meta");
  const regions = useRegions();
  const emps = useEmployees();
  const team = useTeamFilter(useSupervisorScope(""));
  const q = useApi(`/customers?${qs({ q: f.get("q"), status: f.get("status"), category: f.get("category"), tag: f.get("tag"), employee: f.get("employee"), region: f.get("region"), limit: 1000 })}`);
  const items = (q.data?.items || []).filter((c) => !team || (c.assigned_employee && team(c.assigned_employee.id)));
  const m = meta.data;

  return (
    <div data-testid="customers-page">
      <PageHeader
        title="Customers"
        subtitle={`${items.length} customers & sites`}
        actions={
          <>
            <Button variant="outline" onClick={() => setImportOpen(true)} data-testid="customers-import-button"><FileUp className="h-4 w-4" /> Import</Button>
            <Button onClick={() => setCreateOpen(true)} data-testid="customers-new-button"><Plus className="h-4 w-4" /> New customer</Button>
          </>
        }
      >
        <form className="flex flex-wrap items-center gap-2 rounded-xl border border-border bg-card p-2.5 shadow-sm" onSubmit={(e) => { e.preventDefault(); f.set({ q: text }); }}>
          <div className="relative w-[260px]">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
            <label htmlFor="customers-search" className="sr-only">Search customers</label>
            <input id="customers-search" className="fp-input h-9 pl-9" placeholder="Search name, site, contact…" value={text} onChange={(e) => setText(e.target.value)} onBlur={() => f.set({ q: text })} data-testid="customers-search-input" />
          </div>
          <Select id="customers-status" data-testid="customers-status-filter" className="h-9 w-[140px]" value={f.get("status")} onChange={(v) => f.set({ status: v })} placeholder="All statuses" options={(m?.statuses || []).map((s) => [s.key, s.label])} />
          <Select id="customers-category" data-testid="customers-category-filter" className="h-9 w-[150px]" value={f.get("category")} onChange={(v) => f.set({ category: v })} placeholder="All categories" options={(m?.categories || []).map((c) => [c, c])} />
          <Select id="customers-tag" data-testid="customers-tag-filter" className="h-9 w-[130px]" value={f.get("tag")} onChange={(v) => f.set({ tag: v })} placeholder="All tags" options={(m?.tags || []).map((c) => [c, c])} />
          <Select id="customers-employee" data-testid="customers-employee-filter" className="h-9 w-[170px]" value={f.get("employee")} onChange={(v) => f.set({ employee: v })} placeholder="All employees" options={(emps.data?.items || []).map((u) => [u.id, u.name])} />
          <Select id="customers-region" data-testid="customers-region-filter" className="h-9 w-[130px]" value={f.get("region")} onChange={(v) => f.set({ region: v })} placeholder="All regions" options={(regions.data?.items || []).map((r) => [r.id, r.name])} />
          <FocusNotice />
        </form>
      </PageHeader>
      <ErrorBox error={q.error} onRetry={q.refetch} />
      <div className="fp-card overflow-x-auto">
        {q.isLoading ? <Loading /> : !items.length ? <Empty title="No customers match" hint="Change the search or filters, or add a customer." /> : (
          <table className="w-full" data-testid="customers-table">
            <thead>
              <tr>{["Customer", "Category", "Status", "Address", "Employee", "Supervisor", "Region", "Sites"].map((h) => <th key={h} className="fp-th">{h}</th>)}</tr>
            </thead>
            <tbody className="divide-y divide-border">
              {items.map((c) => (
                <tr key={c.id} onClick={() => navigate(`/customers/${c.id}`)} className="cursor-pointer hover:bg-muted/50" data-testid={`customer-row-${c.id}`}>
                  <td className="fp-td">
                    <span className="flex items-center gap-2 font-semibold">{c.name} <DemoBadge show={c.is_demo} /></span>
                    {c.tags?.length ? <span className="text-xs text-muted-foreground">{c.tags.join(" · ")}</span> : null}
                  </td>
                  <td className="fp-td">{c.category}</td>
                  <td className="fp-td"><Chip tone={STATUS_TONE[c.status]}>{c.status_label}</Chip></td>
                  <td className="fp-td max-w-[280px]">
                    <span className="line-clamp-2 text-muted-foreground">{c.address || "—"}</span>
                    {c.missing_location ? <span className="mt-0.5 flex items-center gap-1 text-xs text-[var(--c-warning)]"><MapPinOff className="h-3 w-3" /> No map location</span> : null}
                  </td>
                  <td className="fp-td">{c.assigned_employee?.name || "—"}</td>
                  <td className="fp-td">{c.assigned_supervisor?.name || "—"}</td>
                  <td className="fp-td">{c.region?.name || "—"}</td>
                  <td className="fp-td tabular-nums">{c.site_count}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
      <CustomerDialog open={createOpen} onOpenChange={setCreateOpen} onSaved={(c) => c?.id && navigate(`/customers/${c.id}`)} />
      <ImportDialog open={importOpen} onOpenChange={setImportOpen} defaultKind="customers" />
    </div>
  );
}
