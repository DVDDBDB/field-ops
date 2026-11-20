import { qs } from "@/lib/api";
import { useApi, useFilters, useScopeParams } from "@/lib/hooks";
import { ATT_TONE } from "@/lib/fmt";
import { Chip, DemoBadge, Empty, ErrorBox, Loading, PageHeader, Select } from "@/components/common";
import { FilterBar, FocusNotice, RangeControl, ScopeFilters } from "@/components/filters";

const STATUS = [["checked_in", "Checked in"], ["checked_out", "Checked out"], ["not_checked_in", "Not checked in"], ["day_off", "Day off"], ["on_leave", "On leave"], ["holiday", "Holiday"]];

export default function Attendance() {
  const f = useFilters({ range: "today" });
  const scope = useScopeParams(f);
  const custom = f.get("range") === "custom";
  const ready = !custom || (f.get("from") && f.get("to"));
  const q = useApi(ready ? `/web/attendance?${qs({ range: f.get("range"), from: custom ? f.get("from") : "", to: custom ? f.get("to") : "", ...scope })}` : null);
  const status = f.get("status");
  const rows = (q.data?.rows || []).filter((r) => !status || r.status === status);
  const counts = (q.data?.rows || []).reduce((o, r) => ({ ...o, [r.status]: (o[r.status] || 0) + 1 }), {});

  return (
    <div data-testid="attendance-page">
      <PageHeader title="Attendance" subtitle={q.data ? `${q.data.range.from} → ${q.data.range.to} · ${rows.length} rows` : "Check-in, check-out and working hours"}>
        <FilterBar>
          <RangeControl f={f} testId="attendance-range" />
          <ScopeFilters f={f} prefix="attendance" />
          <Select id="attendance-status" data-testid="attendance-status-filter" className="h-9 w-[150px]" value={status} onChange={(v) => f.set({ status: v })} placeholder="All statuses" options={STATUS} />
          <FocusNotice />
        </FilterBar>
      </PageHeader>
      <div className="mb-4 flex flex-wrap gap-2" data-testid="attendance-summary">
        {STATUS.map(([k, l]) => <Chip key={k} tone={ATT_TONE[k]} data-testid={`attendance-count-${k}`}>{l}: {counts[k] || 0}</Chip>)}
      </div>
      <ErrorBox error={q.error} onRetry={q.refetch} />
      <div className="fp-card overflow-x-auto">
        {q.isLoading ? <Loading rows={8} /> : !rows.length ? <Empty title="No attendance rows" hint="Change the date range or filters." /> : (
          <table className="w-full" data-testid="attendance-table">
            <thead>
              <tr>{["Date", "Employee", "Status", "Check-in", "Check-in place", "Check-out", "Check-out place", "Hours", "Break min", "Flags"].map((h) => <th key={h} className="fp-th">{h}</th>)}</tr>
            </thead>
            <tbody className="divide-y divide-border">
              {rows.map((r) => (
                <tr key={`${r.employee_id}-${r.date}`} className="hover:bg-muted/40" data-testid={`attendance-row-${r.employee_id}-${r.date}`}>
                  <td className="fp-td whitespace-nowrap tabular-nums">{r.date}</td>
                  <td className="fp-td"><span className="flex items-center gap-2 font-semibold">{r.employee} <DemoBadge show={r.demo} /></span><span className="text-xs text-muted-foreground">{r.employee_code}</span></td>
                  <td className="fp-td"><Chip tone={ATT_TONE[r.status] || "neutral"}>{r.status_label}</Chip></td>
                  <td className="fp-td tabular-nums">{r.check_in || "—"}</td>
                  <td className="fp-td max-w-[220px] text-muted-foreground">{r.check_in_place || "—"}</td>
                  <td className="fp-td tabular-nums">{r.check_out || "—"}</td>
                  <td className="fp-td max-w-[220px] text-muted-foreground">{r.check_out_place || "—"}</td>
                  <td className="fp-td tabular-nums font-semibold">{r.working_hours || "—"}</td>
                  <td className="fp-td tabular-nums" data-testid={`attendance-break-${r.employee_id}-${r.date}`}>{r.break_minutes ? `${r.break_minutes} min` : "—"}</td>
                  <td className="fp-td">{r.low_accuracy ? <Chip tone="warning" plain data-testid={`attendance-low-accuracy-${r.employee_id}-${r.date}`}>Low accuracy</Chip> : null}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
