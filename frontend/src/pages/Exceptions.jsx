import { useNavigate } from "react-router-dom";
import { MapPinned } from "lucide-react";
import { qs } from "@/lib/api";
import { useApi, useEmployees, useFilters, useSupervisorScope, useTeamFilter } from "@/lib/hooks";
import { Chip, Empty, ErrorBox, Loading, PageHeader, Select } from "@/components/common";
import { FilterBar, FocusNotice } from "@/components/filters";
import { Button } from "@/components/ui/button";
import { AlertDialog, ALERT_STATUS_TONE } from "@/components/AlertDialog";

const SEV = { high: "error", medium: "warning", low: "info" };

export default function Exceptions() {
  const navigate = useNavigate();
  const f = useFilters({});
  const q = useApi(`/exceptions?${qs({ type: f.get("type"), status: f.get("status"), limit: 300 })}`);
  const emps = useEmployees();
  const team = useTeamFilter(useSupervisorScope(""));
  const emp = f.get("employee_id");
  const items = (q.data?.items || []).filter((x) => (!team || team(x.user?.id)) && (!emp || x.user?.id === emp));
  const alerts = useApi("/alerts?limit=1");
  const counts = alerts.data?.counts || {};

  return (
    <div data-testid="exceptions-page">
      <PageHeader title="Exceptions" subtitle="Inactivity, no signal, outside work area, GPS risk and missed visits">
        <FilterBar>
          <Select id="exceptions-type" data-testid="exceptions-type-filter" className="h-9 w-[220px]" value={f.get("type")} onChange={(v) => f.set({ type: v })} placeholder="All types" options={(q.data?.types || []).map((t) => [t.key, t.label])} />
          <Select id="exceptions-status" data-testid="exceptions-status-filter" className="h-9 w-[140px]" value={f.get("status")} onChange={(v) => f.set({ status: v })} placeholder="Any status" options={[["open", "Open"], ["acknowledged", "Acknowledged"], ["resolved", "Resolved"]]} />
          <Select id="exceptions-employee" data-testid="exceptions-employee-filter" className="h-9 w-[180px]" value={emp} onChange={(v) => f.set({ employee_id: v })} placeholder="All employees" options={(emps.data?.items || []).map((u) => [u.id, u.name])} />
          <FocusNotice />
        </FilterBar>
      </PageHeader>
      <div className="mb-4 flex flex-wrap items-center gap-2" data-testid="alert-counts">
        <span className="text-xs font-semibold text-muted-foreground">Alerts:</span>
        {[["open", "Open"], ["acknowledged", "Acknowledged"], ["resolved", "Resolved"]].map(([k, l]) => (
          <button key={k} onClick={() => f.set({ status: f.get("status") === k ? "" : k })} data-testid={`alert-count-${k}`}>
            <Chip tone={ALERT_STATUS_TONE[k]} className={f.get("status") === k ? "ring-2 ring-ring" : ""}>{l}: {counts[k] ?? 0}</Chip>
          </button>
        ))}
      </div>
      <ErrorBox error={q.error} onRetry={q.refetch} />
      <div className="fp-card overflow-x-auto">
        {q.isLoading ? <Loading rows={8} /> : !items.length ? <Empty title="No exceptions" hint="Nothing matches these filters." /> : (
          <table className="w-full" data-testid="exceptions-table">
            <thead><tr>{["Exception", "Employee", "When", "Severity", "Status", "Escalation", ""].map((h, i) => <th key={i} className="fp-th">{h}</th>)}</tr></thead>
            <tbody className="divide-y divide-border">
              {items.map((x) => (
                <tr key={x.id} className={x.is_alert ? "cursor-pointer hover:bg-muted/40" : "hover:bg-muted/40"} onClick={() => x.is_alert && f.set({ alert: x.id })} data-testid={`exception-row-${x.id}`}>
                  <td className="fp-td font-semibold">
                    {x.is_alert ? <button className="text-left hover:underline" onClick={(e) => { e.stopPropagation(); f.set({ alert: x.id }); }} data-testid={`exception-open-alert-${x.id}`}>{x.label}</button> : x.label}
                  </td>
                  <td className="fp-td">{x.user?.name}</td>
                  <td className="fp-td whitespace-nowrap tabular-nums">{x.date} {x.time}</td>
                  <td className="fp-td"><Chip tone={SEV[x.severity] || "neutral"} plain className="capitalize">{x.severity}</Chip></td>
                  <td className="fp-td"><Chip tone={ALERT_STATUS_TONE[x.status] || "neutral"} className="capitalize" data-testid={`exception-status-${x.id}`}>{x.status}</Chip></td>
                  <td className="fp-td text-xs">{x.escalation_level ? <Chip tone="error" plain>Level {x.escalation_level}</Chip> : x.is_alert ? <span className="text-muted-foreground">—</span> : null}</td>
                  <td className="fp-td text-right">
                    <Button size="sm" variant="outline" onClick={(e) => { e.stopPropagation(); navigate(`/live?${qs({ focus: x.user?.id, lat: x.lat, lng: x.lng })}`); }} data-testid={`exception-view-on-map-${x.id}`}>
                      <MapPinned className="h-4 w-4" /> View on map
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
      <AlertDialog id={f.get("alert")} onClose={() => f.set({ alert: "" })} />
    </div>
  );
}
