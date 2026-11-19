import { useMemo, useState } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { toast } from "sonner";
import { api, qs } from "@/lib/api";
import { useApi, useFilters, useScopeParams, useToday } from "@/lib/hooks";
import { queryClient } from "@/lib/query";
import { addDays, dayLabel, FU_TONE, monthGrid, monthLabel, weekStart } from "@/lib/fmt";
import { Chip, DemoBadge, Empty, ErrorBox, Loading, PageHeader, Segmented, Select } from "@/components/common";
import { FilterBar, FocusNotice, ScopeFilters } from "@/components/filters";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

const STATUSES = [["open", "Open"], ["in_progress", "In progress"], ["done", "Done"], ["cancelled", "Cancelled"]];
const movable = (x) => x.status === "open" || x.status === "in_progress";

function FuChip({ x }) {
  return (
    <div
      draggable={movable(x)}
      onDragStart={(e) => e.dataTransfer.setData("text/fu", x.id)}
      data-testid={`fu-card-${x.id}`}
      title={`${x.time} ${x.customer?.name} — ${x.remarks} (${x.responsible?.name})`}
      className={cn(
        "truncate rounded-md border-l-[3px] bg-card px-1.5 py-1 text-[11px] font-medium shadow-sm",
        x.overdue ? "bar-error tone-error" : `bar-${FU_TONE[x.status]}`,
        movable(x) ? "cursor-grab" : "opacity-60",
      )}
    >
      <span className="font-bold tabular-nums">{x.time}</span> {x.customer?.name}
    </div>
  );
}

function CalendarGrid({ days, items, anchorMonth, today, onDrop, tall }) {
  const [over, setOver] = useState(null);
  const byDay = useMemo(() => {
    const o = {};
    items.forEach((x) => (o[x.date] ||= []).push(x));
    return o;
  }, [items]);
  return (
    <div className="fp-card overflow-hidden" data-testid="follow-ups-calendar">
      <div className="grid grid-cols-7 border-b border-border bg-muted/70">
        {["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map((d) => <div key={d} className="px-3 py-2 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">{d}</div>)}
      </div>
      <div className="grid grid-cols-7">
        {days.map((d) => {
          const list = (byDay[d] || []).sort((a, b) => a.time.localeCompare(b.time));
          return (
            <div
              key={d}
              data-testid={`fu-day-${d}`}
              onDragOver={(e) => { e.preventDefault(); setOver(d); }}
              onDragLeave={() => setOver(null)}
              onDrop={(e) => { e.preventDefault(); setOver(null); const id = e.dataTransfer.getData("text/fu"); if (id) onDrop(id, d); }}
              className={cn("space-y-1 border-b border-r border-border p-1.5 transition-colors", tall ? "min-h-[320px]" : "min-h-[116px]", anchorMonth && d.slice(0, 7) !== anchorMonth && "bg-muted/30", d < today && "bg-muted/50", over === d && "bg-accent")}
            >
              <p className={cn("mb-1 text-xs font-semibold", d === today ? "inline-flex h-5 w-5 items-center justify-center rounded-full bg-primary text-primary-foreground" : "text-muted-foreground")}>{Number(d.slice(8))}</p>
              {list.slice(0, tall ? 20 : 4).map((x) => <FuChip key={x.id} x={x} />)}
              {list.length > (tall ? 20 : 4) ? <p className="text-[11px] text-muted-foreground">+{list.length - 4} more</p> : null}
            </div>
          );
        })}
      </div>
    </div>
  );
}

function TaskList({ items, onStatus }) {
  if (!items.length) return <div className="fp-card"><Empty title="No follow-ups" hint="Nothing matches these filters." /></div>;
  return (
    <div className="fp-card overflow-x-auto">
      <table className="w-full" data-testid="follow-ups-table">
        <thead><tr>{["Due", "Customer", "Remarks", "Responsible", "Status"].map((h) => <th key={h} className="fp-th">{h}</th>)}</tr></thead>
        <tbody className="divide-y divide-border">
          {items.map((x) => (
            <tr key={x.id} className={cn(x.overdue && "bg-[var(--c-error-soft)]/60")} data-testid={`fu-row-${x.id}`}>
              <td className="fp-td whitespace-nowrap">
                <p className="font-semibold tabular-nums">{dayLabel(x.date)} {x.time}</p>
                {x.overdue ? <Chip tone="error" plain data-testid={`fu-overdue-${x.id}`}>Overdue</Chip> : null}
              </td>
              <td className="fp-td"><span className="flex items-center gap-2 font-semibold">{x.customer?.name} <DemoBadge show={x.is_demo} /></span></td>
              <td className="fp-td max-w-[360px]">{x.remarks}{x.repeat_label ? <span className="block text-xs text-muted-foreground">{x.repeat_label}</span> : null}</td>
              <td className="fp-td">{x.responsible?.name}</td>
              <td className="fp-td">
                <label htmlFor={`fu-status-${x.id}`} className="sr-only">Status</label>
                <Select id={`fu-status-${x.id}`} data-testid={`fu-status-${x.id}`} className="h-8 w-[140px]" value={x.status} onChange={(v) => onStatus(x, v)} options={STATUSES} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function FollowUps() {
  const today = useToday();
  const f = useFilters({ view: "month" });
  const scope = useScopeParams(f, ["employee_id", "branch_id", "department_id", "region_id"]);
  const view = f.get("view");
  const anchor = f.get("date") || today;
  const overdueOnly = f.get("overdue") === "1";
  const days = view === "week" ? Array.from({ length: 7 }, (_, i) => addDays(weekStart(anchor), i)) : monthGrid(anchor);
  const from = view === "list" ? addDays(today, overdueOnly ? -92 : -30) : days[0];
  const to = view === "list" ? (overdueOnly ? today : addDays(today, 60)) : days[days.length - 1];
  const q = useApi(`/web/follow-ups?${qs({ range: "custom", from, to, ...scope })}`);
  const status = f.get("status");
  const items = (q.data?.items || []).filter((x) => (!status || x.status === status) && (!overdueOnly || x.overdue));

  // REQ-269/270: drop on a day reschedules; the backend rejects past days with the exact message.
  const onDrop = async (id, date) => {
    const x = items.find((i) => i.id === id);
    if (!x || x.date === date) return;
    try {
      await api(`/web/follow-ups/${id}/reschedule`, { method: "POST", body: { date, time: x.time } });
      toast.success(`Rescheduled to ${dayLabel(date)}`);
      queryClient.invalidateQueries();
    } catch (e) {
      toast.error(e.message);
    }
  };
  const onStatus = async (x, s) => {
    try {
      await api(`/follow-ups/${x.id}`, { method: "PATCH", body: { status: s } });
      toast.success("Status updated");
      queryClient.invalidateQueries();
    } catch (e) {
      toast.error(e.message);
    }
  };
  const shift = (n) => f.set({ date: view === "week" ? addDays(anchor, n * 7) : addDays(`${anchor.slice(0, 7)}-15`, n * 30) });

  return (
    <div data-testid="follow-ups-page">
      <PageHeader title="Follow-ups" subtitle={view === "list" ? "Task list" : view === "week" ? `${dayLabel(days[0])} – ${dayLabel(days[6])}` : monthLabel(anchor)}>
        <FilterBar>
          <Segmented value={view} onChange={(v) => f.set({ view: v })} testId="follow-ups-view" options={[["month", "Month"], ["week", "Week"], ["list", "Task list"]]} />
          {view !== "list" ? (
            <div className="flex items-center gap-1">
              <Button variant="ghost" size="icon" onClick={() => shift(-1)} aria-label="Previous" data-testid="follow-ups-prev"><ChevronLeft className="h-4 w-4" /></Button>
              <Button variant="outline" size="sm" onClick={() => f.set({ date: "" })} data-testid="follow-ups-today">Today</Button>
              <Button variant="ghost" size="icon" onClick={() => shift(1)} aria-label="Next" data-testid="follow-ups-next"><ChevronRight className="h-4 w-4" /></Button>
            </div>
          ) : (
            <Button variant={overdueOnly ? "default" : "outline"} size="sm" onClick={() => f.set({ overdue: overdueOnly ? "" : "1" })} data-testid="follow-ups-overdue-toggle">Overdue only</Button>
          )}
          <ScopeFilters f={f} show={["supervisor", "employee", "region", "branch"]} prefix="follow-ups" />
          <Select id="follow-ups-status" data-testid="follow-ups-status-filter" className="h-9 w-[140px]" value={status} onChange={(v) => f.set({ status: v })} placeholder="All statuses" options={STATUSES} />
          <FocusNotice />
        </FilterBar>
      </PageHeader>
      <ErrorBox error={q.error} onRetry={q.refetch} />
      {q.isLoading ? <Loading rows={8} /> : view === "list" ? <TaskList items={items} onStatus={onStatus} /> : (
        <CalendarGrid days={days} items={items} anchorMonth={view === "month" ? anchor.slice(0, 7) : null} today={today} onDrop={onDrop} tall={view === "week"} />
      )}
      {view !== "list" ? <p className="mt-3 text-xs text-muted-foreground">Drag a follow-up onto another day to reschedule it. Overdue items are shown in red.</p> : null}
    </div>
  );
}
