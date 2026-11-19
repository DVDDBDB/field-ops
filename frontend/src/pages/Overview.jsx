import { useMemo } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ArrowUpRight, CheckCircle2, ClipboardCheck, Clock3, FileWarning, Gauge, Siren, TimerOff, UserCheck, UserX } from "lucide-react";
import { useApi, useFilters, useScopeParams, useSupervisorScope, useTeamFilter } from "@/lib/hooks";
import { qs } from "@/lib/api";
import { HEX, LIVE_TONE } from "@/lib/fmt";
import { MapCanvas } from "@/lib/maps";
import { Card, Chip, Empty, ErrorBox, PageHeader } from "@/components/common";
import { FilterBar, FocusNotice, RangeControl, ScopeFilters } from "@/components/filters";
import { cn } from "@/lib/utils";
import { NeedsAttention } from "@/components/NeedsAttention";

const KPIS = [
  { key: "checked_in", label: "Checked in", icon: UserCheck, tone: "success", to: (r) => `/attendance?${r}&status=checked_in` },
  { key: "not_checked_in", label: "Not checked in", icon: UserX, tone: "neutral", to: (r) => `/attendance?${r}&status=not_checked_in` },
  { key: "planned", label: "Planned", icon: Clock3, tone: "info", to: (r) => `/visits?tab=planned&${r}` },
  { key: "completed", label: "Completed", icon: CheckCircle2, tone: "success", to: (r) => `/visits?tab=completed&${r}` },
  { key: "report_pending", label: "Report pending", icon: FileWarning, tone: "warning", to: (r) => `/visits?tab=report_pending&${r}` },
  { key: "missed", label: "Missed", icon: TimerOff, tone: "error", to: (r) => `/visits?tab=missed&${r}` },
  { key: "urgent", label: "Urgent", icon: Siren, tone: "error", to: (r) => `/visits?tab=urgent&${r}` },
  { key: "overdue_follow_ups", label: "Follow-ups overdue", icon: ClipboardCheck, tone: "orange", to: () => `/follow-ups?view=list&overdue=1` },
  { key: "km_travelled", label: "Km travelled", icon: Gauge, tone: "info", to: (r) => `/reports?kind=travel&${r}`, fmt: (v) => `${Number(v || 0).toFixed(1)}` },
];

function Kpi({ k, value, href, loading }) {
  return (
    <Link
      to={href}
      data-testid={`kpi-${k.key}`}
      className="group fp-card fade-up relative flex flex-col gap-3 p-4 transition-all hover:-translate-y-0.5 hover:border-ring/40 hover:shadow-md"
    >
      <div className="flex items-center justify-between">
        <span className={cn("flex h-8 w-8 items-center justify-center rounded-lg", `tone-${k.tone}`)}>
          <k.icon className="h-4 w-4" />
        </span>
        <ArrowUpRight className="h-4 w-4 text-muted-foreground opacity-0 transition-opacity group-hover:opacity-100" />
      </div>
      <div>
        <p className="text-[28px] font-bold leading-none tracking-tight tabular-nums" data-testid={`kpi-${k.key}-value`}>
          {loading ? <span className="inline-block h-7 w-10 animate-pulse rounded bg-muted" /> : k.fmt ? k.fmt(value) : value ?? 0}
        </p>
        <p className="mt-1.5 text-xs font-semibold text-muted-foreground">{k.label}</p>
      </div>
    </Link>
  );
}

function LiveWidget() {
  const navigate = useNavigate();
  const live = useApi("/tracking/live", { refetchInterval: 30000 });
  const team = useTeamFilter(useSupervisorScope(""));
  const items = useMemo(() => (live.data?.items || []).filter((m) => !team || team(m.user.id)), [live.data, team]);
  const markers = useMemo(
    () => items.filter((m) => m.last_point).map((m) => ({ id: m.user.id, lat: m.last_point.lat, lng: m.last_point.lng, color: HEX[LIVE_TONE[m.status]], title: m.user.name })),
    [items],
  );
  return (
    <Card title="Live map" testId="overview-live-widget" bodyClass="p-0" className="xl:col-span-2" action={<Link to="/live" className="text-xs font-semibold text-primary hover:underline" data-testid="overview-open-live-map">Open live map →</Link>}>
      <div className="grid grid-cols-1 md:grid-cols-[1fr_260px]">
        <div className="h-[300px] p-3">
          <MapCanvas markers={markers} onMarkerClick={(id) => navigate(`/live?focus=${id}`)} testId="overview-map" />
        </div>
        <ul className="max-h-[300px] divide-y divide-border overflow-y-auto border-l border-border" data-testid="overview-live-list">
          {items.length === 0 ? <Empty title="No one checked in yet" /> : null}
          {items.map((m) => (
            <li key={m.user.id}>
              <Link to={`/live?focus=${m.user.id}`} className="flex items-center justify-between gap-2 px-4 py-2.5 text-sm hover:bg-muted/60">
                <span className="truncate font-medium">{m.user.name}</span>
                <Chip tone={LIVE_TONE[m.status]}>{m.status_label}</Chip>
              </Link>
            </li>
          ))}
        </ul>
      </div>
    </Card>
  );
}

export default function Overview() {
  const f = useFilters({ range: "today" });
  const scope = useScopeParams(f);
  const rangeQ = qs({ range: f.get("range"), from: f.get("range") === "custom" ? f.get("from") : "", to: f.get("range") === "custom" ? f.get("to") : "" });
  const ready = f.get("range") !== "custom" || (f.get("from") && f.get("to"));
  const q = useApi(ready ? `/web/overview?${rangeQ}&${qs(scope)}` : null);
  const k = q.data?.kpis || {};

  return (
    <div data-testid="overview-page">
      <PageHeader title="Overview" subtitle={q.data ? `${q.data.range.from} → ${q.data.range.to} · ${k.employees ?? 0} field employees in scope` : "Your operation at a glance"}>
        <FilterBar>
          <RangeControl f={f} testId="overview-range" />
          <ScopeFilters f={f} show={["supervisor", "region", "branch", "department"]} prefix="overview" />
          <FocusNotice />
        </FilterBar>
      </PageHeader>
      <ErrorBox error={q.error} onRetry={q.refetch} />
      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-5 2xl:grid-cols-9">
        {KPIS.map((kp) => (
          <Kpi key={kp.key} k={kp} value={k[kp.key]} loading={q.isLoading} href={kp.to(rangeQ)} />
        ))}
      </div>
      <NeedsAttention />
      <div className="mt-6 grid grid-cols-1 gap-6 xl:grid-cols-3">
        <LiveWidget />
        <div className="flex flex-col gap-6">
          <Card title="Latest exceptions" testId="overview-exceptions" bodyClass="p-0" action={<Link to="/exceptions" className="text-xs font-semibold text-primary hover:underline">View all →</Link>}>
            {(q.data?.latest_exceptions || []).length === 0 ? (
              <Empty title="No exceptions" hint="Inactivity, no signal, GPS risk and missed visits show here." />
            ) : (
              <ul className="divide-y divide-border">
                {q.data.latest_exceptions.map((e) => (
                  <li key={e.id} className="px-5 py-3" data-testid={`overview-exception-${e.id}`}>
                    <p className="text-sm font-medium">{e.label}</p>
                    <p className="text-xs text-muted-foreground">
                      {e.employee} · {e.date}
                    </p>
                  </li>
                ))}
              </ul>
            )}
          </Card>
          <Card title="Plans awaiting approval" testId="overview-plans" bodyClass="p-0" action={<Link to="/plans" className="text-xs font-semibold text-primary hover:underline">Open plans →</Link>}>
            {(q.data?.plans_awaiting_approval || []).length === 0 ? (
              <Empty title="No plans waiting" hint="Submitted plans appear here for approval." />
            ) : (
              <ul className="divide-y divide-border">
                {q.data.plans_awaiting_approval.map((p) => (
                  <li key={p.id}>
                    <Link to={`/plans?employee=${p.employee?.id}&date=${p.date}`} className="flex items-center justify-between px-5 py-3 text-sm hover:bg-muted/60" data-testid={`overview-plan-${p.id}`}>
                      <span className="font-medium">{p.employee?.name}</span>
                      <span className="text-xs text-muted-foreground">
                        {p.date} · {p.stops} stops
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>
      </div>
    </div>
  );
}
