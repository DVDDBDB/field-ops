import { useState } from "react";
import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { FileDown, FileSpreadsheet, Sparkles } from "lucide-react";
import { toast } from "sonner";
import { download, qs } from "@/lib/api";
import { useApi, useFilters, useScopeParams } from "@/lib/hooks";
import { useSession } from "@/lib/auth";
import { Banner, Card, Empty, ErrorBox, Loading, PageHeader, Spinner } from "@/components/common";
import { FilterBar, FocusNotice, RangeControl, ScopeFilters } from "@/components/filters";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

const C = { planned: "#5B7FA6", completed: "#4F8A5B", missed: "#C25450", drive: "#C98A2E", site: "#4F8A5B", km: "#7A6FB0", rate: "#2B6E4F" };
const tip = { contentStyle: { background: "hsl(var(--popover))", border: "1px solid hsl(var(--border))", borderRadius: 10, fontSize: 12, color: "hsl(var(--foreground))" }, cursor: { fill: "hsl(var(--muted))", opacity: 0.5 } };
const axis = { tick: { fill: "currentColor", fontSize: 11 }, stroke: "currentColor", tickLine: false };

function ChartCard({ id, title, children, height = 260, note, hl }) {
  return (
    <Card title={title} testId={`analytics-${id}`} className={cn("scroll-mt-24", hl && "ring-2 ring-ring")}>
      <div id={`analytics-${id}`} />
      {note ? <div className="mb-3"><Banner tone="info" testId={`analytics-${id}-note`}>{note}</Banner></div> : null}
      {children ? <div className="text-muted-foreground" style={{ height }}><ResponsiveContainer width="100%" height="100%">{children}</ResponsiveContainer></div> : null}
    </Card>
  );
}

const grid = <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" vertical={false} />;

function bars(data, x, series, opts = {}) {
  return (
    <BarChart data={data} layout={opts.vertical ? "vertical" : "horizontal"} margin={{ left: opts.vertical ? 40 : 0, right: 12, top: 4 }}>
      {grid}
      {opts.vertical ? <><XAxis type="number" {...axis} /><YAxis type="category" dataKey={x} width={120} {...axis} /></> : <><XAxis dataKey={x} {...axis} interval={0} angle={data.length > 6 ? -25 : 0} textAnchor={data.length > 6 ? "end" : "middle"} height={data.length > 6 ? 60 : 30} /><YAxis {...axis} /></>}
      <Tooltip {...tip} />
      {series.length > 1 ? <Legend wrapperStyle={{ fontSize: 12 }} /> : null}
      {series.map(([k, name, color, stack]) => <Bar key={k} dataKey={k} name={name} fill={color} stackId={stack} radius={stack ? 0 : [4, 4, 0, 0]} maxBarSize={36} />)}
    </BarChart>
  );
}

function Insights({ params, onLink }) {
  const s = useSession();
  const off = s.company?.ai_features?.analytics_insights === false;
  const q = useApi(off ? null : `/analytics/insights?${params}`);
  if (off || q.error?.status === 403) return null;
  return (
    <Card title={<span className="flex items-center gap-2"><Sparkles className="h-4 w-4 text-primary" /> AI insights</span>} testId="analytics-insights">
      {q.isLoading ? <Loading rows={3} /> : q.error ? <ErrorBox error={q.error} /> : !q.data?.items?.length ? <Empty title={q.data?.message || "No insights for this range"} /> : (
        <ol className="space-y-2">
          {q.data.items.map((it, i) => (
            <li key={i}>
              <button onClick={() => onLink(it.link)} className="flex w-full gap-3 rounded-lg p-2.5 text-left text-sm transition-colors hover:bg-muted/60" data-testid={`analytics-insight-${i}`}>
                <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-primary text-[10px] font-bold text-primary-foreground">{i + 1}</span>
                <span className="flex-1">{it.text} <span className="whitespace-nowrap text-xs font-semibold text-primary">See data →</span></span>
              </button>
            </li>
          ))}
        </ol>
      )}
    </Card>
  );
}

export default function Analytics() {
  const f = useFilters({ range: "month" });
  const scope = useScopeParams(f, ["region_id", "branch_id", "department_id"]);
  const [hl, setHl] = useState(null);
  const [busy, setBusy] = useState(null);
  const custom = f.get("range") === "custom";
  const ready = !custom || (f.get("from") && f.get("to"));
  const params = qs({ range: f.get("range"), from: custom ? f.get("from") : "", to: custom ? f.get("to") : "", ...scope });
  const q = useApi(ready ? `/analytics?${params}` : null);
  const d = q.data;
  const t = d?.totals || {};

  const exp = async (format) => {
    setBusy(format);
    try {
      toast.success(`Downloaded ${await download(`/analytics/export?${params}&format=${format}`, `analytics.${format}`)}`);
    } catch (e) {
      toast.error(e.message);
    } finally {
      setBusy(null);
    }
  };
  const onLink = (l) => {
    const sec = { totals: "trend", per_employee: "per-employee", location: "location", supervisor: "supervisor", travel_efficiency: "travel", workload: "workload", branch: "location", route_efficiency: "route" }[l?.section] || l?.section;
    setHl(sec);
    document.querySelector(`[data-testid="analytics-${sec}"]`)?.scrollIntoView({ behavior: "smooth", block: "start" });
    setTimeout(() => setHl(null), 2500);
  };
  const kpis = [["completion_rate", "Completion rate", "%"], ["planned", "Planned"], ["completed", "Completed"], ["missed", "Missed"], ["km", "Km (GPS)"], ["km_per_completed_visit", "Km / completed visit"], ["avg_site_minutes", "Avg min on site"]];
  const r = d?.route_efficiency;
  const routeData = r ? [{ name: "All employees", planned_km: r.planned_route_km, actual_km: r.actual_gps_km }] : null;

  return (
    <div data-testid="analytics-page">
      <PageHeader title="Analytics" subtitle={d ? `${d.from} → ${d.to}` : "Performance across your scope"}
        actions={<>
          <Button variant="outline" onClick={() => exp("pdf")} disabled={!d || !!busy} data-testid="analytics-export-pdf-button">{busy === "pdf" ? <Spinner /> : <FileDown className="h-4 w-4" />} Export PDF</Button>
          <Button variant="outline" onClick={() => exp("xlsx")} disabled={!d || !!busy} data-testid="analytics-export-excel-button">{busy === "xlsx" ? <Spinner /> : <FileSpreadsheet className="h-4 w-4" />} Export Excel</Button>
        </>}>
        <FilterBar>
          <RangeControl f={f} testId="analytics-range" />
          <ScopeFilters f={f} show={["supervisor", "region", "branch", "department"]} prefix="analytics" />
          <FocusNotice />
        </FilterBar>
      </PageHeader>
      <ErrorBox error={q.error} onRetry={q.refetch} />
      {q.isLoading ? <Loading rows={8} /> : d ? (
        <div className="space-y-6">
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-7" data-testid="analytics-totals">
            {kpis.map(([k, l, u]) => (
              <div key={k} className="fp-card p-4" data-testid={`analytics-total-${k}`}>
                <p className="text-2xl font-bold tabular-nums">{t[k] ?? 0}{u || ""}</p>
                <p className="mt-1 text-xs font-semibold text-muted-foreground">{l}</p>
              </div>
            ))}
          </div>
          <Insights params={params} onLink={onLink} />
          <div className="grid grid-cols-1 gap-6 2xl:grid-cols-2">
            <ChartCard id="trend" title="Visit completion trend" hl={hl === "trend"}>
              <LineChart data={d.completion_trend} margin={{ right: 12, top: 4 }}>
                {grid}<XAxis dataKey="date" {...axis} /><YAxis yAxisId="l" {...axis} /><YAxis yAxisId="r" orientation="right" domain={[0, 100]} unit="%" {...axis} /><Tooltip {...tip} /><Legend wrapperStyle={{ fontSize: 12 }} />
                <Line yAxisId="l" dataKey="planned" name="Planned" stroke={C.planned} strokeWidth={2} dot={false} />
                <Line yAxisId="l" dataKey="completed" name="Completed" stroke={C.completed} strokeWidth={2.5} dot={{ r: 3 }} />
                <Line yAxisId="l" dataKey="missed" name="Missed" stroke={C.missed} strokeWidth={2} dot={false} />
                <Line yAxisId="r" dataKey="rate" name="Completion %" stroke={C.rate} strokeDasharray="4 4" dot={false} />
              </LineChart>
            </ChartCard>
            <ChartCard id="per-employee" title="Planned vs completed vs missed per employee" hl={hl === "per-employee"}>
              {bars(d.per_employee, "employee", [["planned", "Planned", C.planned], ["completed", "Completed", C.completed], ["missed", "Missed", C.missed]])}
            </ChartCard>
            <ChartCard id="travel" title="Travel efficiency — km per completed visit" hl={hl === "travel"}>
              {bars(d.travel_efficiency, "employee", [["km_per_completed_visit", "Km / completed visit", C.km]])}
            </ChartCard>
            <ChartCard id="drive-site" title="Drive time vs on-site time (min)">
              {bars(d.travel_efficiency, "employee", [["drive_minutes", "Drive", C.drive, "t"], ["site_minutes", "On site", C.site, "t"]])}
            </ChartCard>
            <ChartCard id="workload" title="Workload distribution (visits per employee)" hl={hl === "workload"}>
              {bars(d.workload, "employee", [["visits", "Visits", C.planned]], { vertical: true })}
            </ChartCard>
            <ChartCard id="site-time" title="Average time at sites (min)">
              {bars(d.per_employee, "employee", [["avg_site_minutes", "Avg min on site", C.site]])}
            </ChartCard>
            <ChartCard id="location" title="Location-wise performance (region)" hl={hl === "location"}>
              {bars(d.location, "region", [["planned", "Planned", C.planned], ["completed", "Completed", C.completed], ["missed", "Missed", C.missed]])}
            </ChartCard>
            <ChartCard id="supervisor" title="Supervisor-wise team productivity" hl={hl === "supervisor"}>
              {bars(d.supervisor, "supervisor", [["planned", "Planned", C.planned], ["completed", "Completed", C.completed], ["missed", "Missed", C.missed]])}
            </ChartCard>
            <ChartCard id="branch" title="Branch-wise performance">
              {bars(d.branch, "branch", [["planned", "Planned", C.planned], ["completed", "Completed", C.completed], ["missed", "Missed", C.missed]])}
            </ChartCard>
            <ChartCard id="route" title="Route efficiency — planned route km vs actual GPS km" hl={hl === "route"} note={!routeData?.length ? d.route_note || "No planned route data" : null}>
              {routeData?.length ? bars(routeData, "name", [["planned_km", "Planned km", C.planned], ["actual_km", "Actual GPS km", C.km]]) : null}
            </ChartCard>
          </div>
        </div>
      ) : null}
    </div>
  );
}
