import { useMemo, useState } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { useApi, useEmployees, useFilters, useToday } from "@/lib/hooks";
import { addDays, dayLabel, monthGrid, monthLabel } from "@/lib/fmt";
import { Card, Chip, DemoBadge, Empty, ErrorBox, Loading, PageHeader, Segmented, Select } from "@/components/common";
import { DecideButtons, REQ_TONE } from "@/components/Decisions";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

function OffCalendar({ items, holidays }) {
  const today = useToday();
  const [anchor, setAnchor] = useState(today);
  const days = monthGrid(anchor);
  const off = useMemo(() => {
    const o = {};
    items.filter((l) => l.status === "approved" || l.status === "pending").forEach((l) => {
      for (let d = l.from; d <= l.to; d = addDays(d, 1)) (o[d] ||= []).push(l);
    });
    return o;
  }, [items]);
  const hol = Object.fromEntries((holidays || []).map((h) => [h.date, h]));
  return (
    <Card title={`Who's off · ${monthLabel(anchor)}`} testId="leave-calendar" bodyClass="p-0"
      action={<div className="flex gap-1"><Button size="icon" variant="ghost" className="h-8 w-8" aria-label="Previous month" onClick={() => setAnchor(addDays(`${anchor.slice(0, 7)}-15`, -30))} data-testid="leave-cal-prev"><ChevronLeft className="h-4 w-4" /></Button><Button size="icon" variant="ghost" className="h-8 w-8" aria-label="Next month" onClick={() => setAnchor(addDays(`${anchor.slice(0, 7)}-15`, 30))} data-testid="leave-cal-next"><ChevronRight className="h-4 w-4" /></Button></div>}>
      <div className="grid grid-cols-7">
        {days.map((d) => (
          <div key={d} className={cn("min-h-[84px] space-y-1 border-b border-r border-border p-1.5", d.slice(0, 7) !== anchor.slice(0, 7) && "bg-muted/30", hol[d] && "bg-[var(--c-info-soft)]")} data-testid={`leave-day-${d}`}>
            <p className={cn("text-xs font-semibold", d === today ? "text-primary" : "text-muted-foreground")}>{Number(d.slice(8))}</p>
            {hol[d] ? <p className="truncate text-[11px] font-semibold text-[var(--c-info)]">{hol[d].name}</p> : null}
            {(off[d] || []).slice(0, 3).map((l) => <p key={l.id} className={cn("truncate rounded px-1 text-[11px] font-medium", l.status === "approved" ? "tone-warning" : "tone-neutral")}>{l.employee?.name}</p>)}
            {(off[d] || []).length > 3 ? <p className="text-[10px] text-muted-foreground">+{off[d].length - 3}</p> : null}
          </div>
        ))}
      </div>
    </Card>
  );
}

function Balances() {
  const emps = useEmployees();
  const [uid, setUid] = useState("");
  const id = uid || emps.data?.items?.[0]?.id;
  const q = useApi(id ? `/leave/balances?user_id=${id}` : null);
  return (
    <Card title="Balances" testId="leave-balances" action={<Select id="leave-balance-employee" data-testid="leave-balance-employee" className="h-8 w-[180px]" value={id || ""} onChange={setUid} options={(emps.data?.items || []).map((u) => [u.id, u.name])} />}>
      {q.isLoading ? <Loading rows={3} /> : (
        <div className="grid grid-cols-2 gap-3">
          {(q.data?.items || []).map((b) => (
            <div key={b.key} className="rounded-xl bg-muted/60 p-3" data-testid={`leave-balance-${b.key}`}>
              <p className="text-xs font-semibold text-muted-foreground">{b.name}</p>
              <p className="text-xl font-bold tabular-nums">{b.quota == null ? "No limit" : `${b.remaining} left`}</p>
              <p className="text-[11px] text-muted-foreground">{b.used} used · {b.pending} pending{b.quota != null ? ` · ${b.quota} per year` : ""}</p>
            </div>
          ))}
        </div>
      )}
    </Card>
  );
}

export default function Leave() {
  const f = useFilters({ status: "" });
  const q = useApi(`/leave?mine=false${f.get("status") ? `&status=${f.get("status")}` : ""}`);
  const all = useApi("/leave?mine=false");
  const hol = useApi("/holidays");
  const items = q.data?.items || [];
  return (
    <div data-testid="leave-page">
      <PageHeader title="Leave" subtitle="Team requests, balances and who's off">
        <Segmented value={f.get("status")} onChange={(v) => f.set({ status: v })} testId="leave-status" options={[["", "All"], ["pending", "Pending"], ["approved", "Approved"], ["rejected", "Rejected"], ["cancelled", "Cancelled"]]} />
      </PageHeader>
      <div className="grid grid-cols-1 gap-6 2xl:grid-cols-[1fr_520px]">
        <div className="fp-card overflow-x-auto">
          <ErrorBox error={q.error} />
          {q.isLoading ? <Loading /> : !items.length ? <Empty title="No leave requests" /> : (
            <table className="w-full" data-testid="leave-table">
              <thead><tr>{["Employee", "Type", "Dates", "Days", "Reason", "Status", ""].map((h, i) => <th key={i} className="fp-th">{h}</th>)}</tr></thead>
              <tbody className="divide-y divide-border">
                {items.map((l) => (
                  <tr key={l.id} data-testid={`leave-row-${l.id}`}>
                    <td className="fp-td"><span className="flex items-center gap-2 font-semibold">{l.employee?.name} <DemoBadge show={l.is_demo} /></span></td>
                    <td className="fp-td">{l.type}</td>
                    <td className="fp-td whitespace-nowrap">{dayLabel(l.from)}{l.to !== l.from ? ` – ${dayLabel(l.to)}` : ""}{l.half_day ? ` (${l.half_day} half)` : ""}</td>
                    <td className="fp-td tabular-nums">{l.days}</td>
                    <td className="fp-td max-w-[240px] text-muted-foreground">{l.reason}{l.comment ? <span className="block text-xs">Comment: {l.comment}</span> : null}</td>
                    <td className="fp-td"><Chip tone={REQ_TONE[l.status] || "neutral"} className="capitalize">{l.status}</Chip></td>
                    <td className="fp-td">{l.status === "pending" ? <DecideButtons kind="leave" item={l} testPrefix="leave" /> : null}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
        <div className="space-y-6">
          <Balances />
          <OffCalendar items={all.data?.items || []} holidays={hol.data?.items} />
        </div>
      </div>
    </div>
  );
}
