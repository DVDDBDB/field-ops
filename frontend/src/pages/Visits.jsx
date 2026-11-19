import { useMemo } from "react";
import { useApi, useFilters, useScopeParams } from "@/lib/hooks";
import { qs } from "@/lib/api";
import { Chip, DemoBadge, Empty, ErrorBox, Loading, PageHeader, PriorityChip, Select, StatusChip } from "@/components/common";
import { FilterBar, FocusNotice, RangeControl, ScopeFilters } from "@/components/filters";
import { cn } from "@/lib/utils";

export const TABS = [
  ["planned", "Planned"],
  ["in_progress", "In progress"],
  ["report_pending", "Report pending"],
  ["completed", "Completed"],
  ["missed", "Missed"],
  ["urgent", "Urgent"],
  ["cancelled", "Cancelled"],
];

export default function Visits() {
  const f = useFilters({ tab: "planned", range: "today" });
  const scope = useScopeParams(f);
  const tab = f.get("tab");
  const custom = f.get("range") === "custom";
  const ready = !custom || (f.get("from") && f.get("to"));
  const params = qs({ tab, range: f.get("range"), from: custom ? f.get("from") : "", to: custom ? f.get("to") : "", customer_id: f.get("customer_id"), priority: f.get("priority"), ...scope });
  const q = useApi(ready ? `/web/visits?${params}` : null);
  const customers = useApi("/customers?limit=1000");
  const counts = q.data?.counts || {};
  const items = useMemo(() => q.data?.items || [], [q.data]);

  return (
    <div data-testid="visits-page">
      <PageHeader title="Visits" subtitle={q.data ? `${q.data.range.from} → ${q.data.range.to}` : "Every visit by status"}>
        <FilterBar>
          <RangeControl f={f} testId="visits-range" />
          <ScopeFilters f={f} show={["supervisor", "employee", "priority", "region", "branch", "department"]} prefix="visits" />
          <Select
            id="visits-customer-select"
            data-testid="visits-customer-select"
            className="h-9 w-[180px]"
            value={f.get("customer_id")}
            onChange={(v) => f.set({ customer_id: v })}
            placeholder="All customers"
            options={(customers.data?.items || []).map((c) => [c.id, c.name])}
          />
          <FocusNotice />
        </FilterBar>
      </PageHeader>
      <div role="tablist" className="mb-4 flex flex-wrap gap-1 border-b border-border" data-testid="visits-tabs">
        {TABS.map(([k, l]) => (
          <button
            key={k}
            role="tab"
            aria-selected={tab === k}
            onClick={() => f.set({ tab: k })}
            data-testid={`visits-tab-${k}`}
            className={cn(
              "-mb-px flex items-center gap-2 border-b-2 px-3.5 py-2.5 text-sm font-semibold transition-colors",
              tab === k ? "border-primary text-foreground" : "border-transparent text-muted-foreground hover:text-foreground",
            )}
          >
            {l}
            <span data-testid={`visits-tab-${k}-count`} className={cn("rounded-full px-2 py-px text-xs tabular-nums", tab === k ? "bg-primary text-primary-foreground" : "bg-muted")}>
              {counts[k] ?? 0}
            </span>
          </button>
        ))}
      </div>
      <ErrorBox error={q.error} onRetry={q.refetch} />
      <div className="fp-card overflow-hidden">
        {q.isLoading ? (
          <Loading />
        ) : items.length === 0 ? (
          <Empty title="No visits in this tab" hint="Try another tab, range or filter." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full" data-testid="visits-table">
              <thead>
                <tr>
                  {["When", "Customer & site", "Employee", "Priority", "Status", "Timing"].map((h) => (
                    <th key={h} className="fp-th">
                      {h}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {items.map((m) => (
                  <tr key={m.id} onClick={() => f.set({ visit: m.id })} className="cursor-pointer transition-colors hover:bg-muted/50" data-testid={`visit-row-${m.id}`}>
                    <td className="fp-td whitespace-nowrap">
                      <p className="font-semibold tabular-nums">{m.start_time}–{m.end_time}</p>
                      <p className="text-xs text-muted-foreground">{m.date}</p>
                    </td>
                    <td className="fp-td">
                      <button className="text-left font-semibold hover:underline" onClick={(e) => { e.stopPropagation(); f.set({ visit: m.id }); }} data-testid={`visit-open-${m.id}`}>
                        {m.customer?.name}
                      </button>
                      <p className="text-xs text-muted-foreground">{m.site?.name} · {m.purpose}</p>
                    </td>
                    <td className="fp-td">{m.unassigned ? <Chip tone="warning" plain>Unassigned</Chip> : m.employee?.name}</td>
                    <td className="fp-td"><PriorityChip priority={m.priority} label={m.priority_label} /></td>
                    <td className="fp-td"><StatusChip status={m.status} label={m.status_label} /></td>
                    <td className="fp-td">
                      <div className="flex items-center gap-1.5">
                        <span className="text-xs font-semibold">{m.timing === "fixed" ? "Fixed" : "Flexible"}</span>
                        <DemoBadge show={m.is_demo} />
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
