import { Link } from "react-router-dom";
import { useApi, useFilters } from "@/lib/hooks";
import { dayLabel } from "@/lib/fmt";
import { Chip, DemoBadge, Empty, ErrorBox, Loading, PageHeader } from "@/components/common";
import { DecideButtons, inr } from "@/components/Decisions";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

const TABS = [["plans", "Plans"], ["leave", "Leave"], ["expenses", "Expenses"]];

function Row({ children, testId }) {
  return <li className="flex flex-wrap items-center gap-4 px-5 py-3.5" data-testid={testId}>{children}</li>;
}

export default function Approvals() {
  const f = useFilters({ tab: "plans" });
  const tab = f.get("tab");
  const q = useApi("/approvals", { refetchInterval: 60000 });
  const c = q.data?.counts || {};
  const items = q.data?.[tab] || [];
  return (
    <div data-testid="approvals-page">
      <PageHeader title="Approvals" subtitle="Plans, leave and expenses waiting for you" />
      <div role="tablist" className="mb-4 flex gap-1 border-b border-border">
        {TABS.map(([k, l]) => (
          <button key={k} role="tab" aria-selected={tab === k} onClick={() => f.set({ tab: k })} data-testid={`approvals-tab-${k}`}
            className={cn("-mb-px flex items-center gap-2 border-b-2 px-3.5 py-2.5 text-sm font-semibold", tab === k ? "border-primary" : "border-transparent text-muted-foreground hover:text-foreground")}>
            {l}<span data-testid={`approvals-tab-${k}-count`} className={cn("rounded-full px-2 py-px text-xs tabular-nums", tab === k ? "bg-primary text-primary-foreground" : "bg-muted")}>{c[k] ?? 0}</span>
          </button>
        ))}
      </div>
      <ErrorBox error={q.error} onRetry={q.refetch} />
      <div className="fp-card">
        {q.isLoading ? <Loading /> : !items.length ? <Empty title="Nothing waiting" hint="New requests from your team appear here." /> : (
          <ul className="divide-y divide-border">
            {tab === "plans" && items.map((p) => (
              <Row key={p.id} testId={`approval-plan-${p.id}`}>
                <div className="flex-1"><p className="text-sm font-semibold">{p.employee}</p><p className="text-xs text-muted-foreground">{dayLabel(p.date)} · {p.stops} stops</p></div>
                <Button size="sm" asChild data-testid={`approval-plan-open-${p.id}`}><Link to={`/plans?employee=${p.employee_id}&date=${p.date}`}>Review plan</Link></Button>
              </Row>
            ))}
            {tab === "leave" && items.map((l) => (
              <Row key={l.id} testId={`approval-leave-${l.id}`}>
                <div className="flex-1">
                  <p className="flex items-center gap-2 text-sm font-semibold">{l.employee?.name} <Chip plain tone="info">{l.type}</Chip> <DemoBadge show={l.is_demo} /></p>
                  <p className="text-xs text-muted-foreground">{dayLabel(l.from)}{l.to !== l.from ? ` – ${dayLabel(l.to)}` : ""} · {l.days} day{l.days === 1 ? "" : "s"}{l.half_day ? ` (${l.half_day} half)` : ""} · {l.reason}</p>
                </div>
                <DecideButtons kind="leave" item={l} testPrefix="approval-leave" />
              </Row>
            ))}
            {tab === "expenses" && items.map((x) => (
              <Row key={x.id} testId={`approval-expense-${x.id}`}>
                <div className="flex-1">
                  <p className="flex items-center gap-2 text-sm font-semibold">{x.employee?.name} · {x.type} · {inr(x.amount)} {x.over_limit ? <Chip tone="error" plain>Over policy limit</Chip> : null} <DemoBadge show={x.is_demo} /></p>
                  <p className="text-xs text-muted-foreground">{dayLabel(x.date)}{x.km ? ` · ${x.km} km × ${inr(x.rate)}` : ""} · {x.notes} · <Link className="text-primary hover:underline" to={`/expenses?id=${x.id}`}>Details</Link></p>
                </div>
                <DecideButtons kind="expenses" item={x} testPrefix="approval-expense" />
              </Row>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
