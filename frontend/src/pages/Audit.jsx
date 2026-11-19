import { useMemo, useState } from "react";
import { useInfiniteQuery } from "@tanstack/react-query";
import { FileSpreadsheet } from "lucide-react";
import { toast } from "sonner";
import { api, download, qs } from "@/lib/api";
import { useApi, useFilters } from "@/lib/hooks";
import { Empty, ErrorBox, Kv, Loading, Modal, PageHeader, Select, Spinner } from "@/components/common";
import { FilterBar } from "@/components/filters";
import { DateRangeInputs } from "@/components/DateInput";
import { Button } from "@/components/ui/button";

const TARGETS = [["user", "User"], ["meeting", "Meeting"], ["plan", "Plan"], ["customer", "Customer"], ["follow_up", "Follow-up"], ["company", "Company"], ["permission", "Permission"], ["report", "Report"], ["geofence", "Geofence"], ["settings", "Settings"]];

function Json({ value, testId }) {
  return <pre data-testid={testId} className="max-h-[50vh] overflow-auto whitespace-pre-wrap break-all rounded-lg bg-muted/60 p-3 font-mono text-xs">{value == null ? "—" : JSON.stringify(value, null, 2)}</pre>;
}

export default function Audit() {
  const f = useFilters({});
  const actions = useApi("/audit/actions");
  const users = useApi("/users?limit=500");
  const [open, setOpen] = useState(null);
  const [busy, setBusy] = useState(false);
  const filters = { action: f.get("action"), actor_id: f.get("actor_id"), target_type: f.get("target_type"), from: f.get("from"), to: f.get("to") };
  const fq = qs(filters);
  const q = useInfiniteQuery({
    queryKey: ["audit", fq],
    queryFn: ({ pageParam }) => api(`/audit?${qs({ ...filters, limit: 50, before_id: pageParam })}`),
    initialPageParam: "",
    getNextPageParam: (last) => last?.next_before_id || undefined,
  });
  const items = useMemo(() => (q.data?.pages || []).flatMap((p) => p.items || []), [q.data]);

  const exportXlsx = async () => {
    setBusy(true);
    try {
      const name = await download(`/audit/export?${fq}`, "audit-log.xlsx");
      toast.success(`Downloaded ${name}`);
    } catch (e) {
      toast.error(e.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div data-testid="audit-page">
      <PageHeader title="Audit log" subtitle="Logins, staff and permission changes, AI actions, exports and purges"
        actions={<Button variant="outline" onClick={exportXlsx} disabled={busy} data-testid="audit-export-button">{busy ? <Spinner /> : <FileSpreadsheet className="h-4 w-4" />} Export Excel</Button>}>
        <FilterBar>
          <Select id="audit-action" data-testid="audit-action-filter" className="h-9 w-[200px]" value={f.get("action")} onChange={(v) => f.set({ action: v })} placeholder="All actions" options={(actions.data?.items || []).map((a) => [a.key, a.label])} />
          <Select id="audit-actor" data-testid="audit-actor-filter" className="h-9 w-[180px]" value={f.get("actor_id")} onChange={(v) => f.set({ actor_id: v })} placeholder="All actors" options={(users.data?.items || []).map((u) => [u.id, u.name])} />
          <Select id="audit-target" data-testid="audit-target-filter" className="h-9 w-[150px]" value={f.get("target_type")} onChange={(v) => f.set({ target_type: v })} placeholder="All targets" options={TARGETS} />
          <DateRangeInputs from={f.get("from")} to={f.get("to")} onChange={f.set} idPrefix="audit" fromTestId="audit-from-input" toTestId="audit-to-input" labels />
        </FilterBar>
      </PageHeader>
      <ErrorBox error={q.error} onRetry={q.refetch} />
      <div className="fp-card overflow-x-auto">
        {q.isLoading ? <Loading rows={10} /> : !items.length ? <Empty title="No audit entries" hint="Nothing matches these filters." /> : (
          <table className="w-full" data-testid="audit-table">
            <thead><tr>{["When", "Action", "Actor", "Target", "Change"].map((h) => <th key={h} className="fp-th">{h}</th>)}</tr></thead>
            <tbody className="divide-y divide-border">
              {items.map((e) => (
                <tr key={e.id} onClick={() => setOpen(e)} className="cursor-pointer hover:bg-muted/40" data-testid={`audit-row-${e.id}`}>
                  <td className="fp-td whitespace-nowrap text-muted-foreground">{e.created_at_local}</td>
                  <td className="fp-td font-semibold">{e.action_label}</td>
                  <td className="fp-td">{e.actor?.name || e.actor_type}</td>
                  <td className="fp-td">{e.target ? `${e.target.name || e.target.id} (${e.target.type})` : "—"}</td>
                  <td className="fp-td text-xs text-muted-foreground">{e.before || e.after ? "Before / after recorded" : "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
      {q.hasNextPage ? (
        <div className="mt-4 flex justify-center">
          <Button variant="outline" onClick={() => q.fetchNextPage()} disabled={q.isFetchingNextPage} data-testid="audit-load-more">{q.isFetchingNextPage ? <Spinner /> : null} Load more</Button>
        </div>
      ) : null}
      <Modal open={!!open} onOpenChange={(o) => !o && setOpen(null)} title={open?.action_label} description={open?.created_at_local} className="sm:max-w-3xl" testId="audit-detail-dialog">
        {open ? (
          <div className="space-y-4">
            <div className="grid grid-cols-2 gap-4">
              <Kv label="Actor">{open.actor ? `${open.actor.name} (${open.actor.role || open.actor.type})` : open.actor_type}</Kv>
              <Kv label="Target">{open.target ? `${open.target.name || open.target.id} (${open.target.type})` : "—"}</Kv>
            </div>
            <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
              <div><p className="mb-1.5 text-xs font-semibold text-muted-foreground">Before</p><Json value={open.before} testId="audit-before" /></div>
              <div><p className="mb-1.5 text-xs font-semibold text-muted-foreground">After</p><Json value={open.after} testId="audit-after" /></div>
            </div>
            {open.meta ? <div><p className="mb-1.5 text-xs font-semibold text-muted-foreground">Details</p><Json value={open.meta} testId="audit-meta" /></div> : null}
          </div>
        ) : null}
      </Modal>
    </div>
  );
}
