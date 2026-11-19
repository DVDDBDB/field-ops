import { CalendarPlus, ListPlus, RefreshCw, Sparkles } from "lucide-react";
import { api } from "@/lib/api";
import { useApi, useRun } from "@/lib/hooks";
import { useSession } from "@/lib/auth";
import { Card, Chip, Empty, ErrorBox, Loading, Spinner } from "@/components/common";
import { Button } from "@/components/ui/button";

const REL_TONE = { "At risk": "error", Healthy: "success", Growing: "success", New: "info", Cold: "neutral" };

// REQ-324…326: cached AI summary + up to 3 next actions that only act on click.
export function CustomerInsights({ cid }) {
  const s = useSession();
  const off = s.company?.ai_features?.customer_insights === false;
  const path = `/customers/${cid}/insights`;
  const q = useApi(off ? null : path);
  const { busy, run } = useRun();
  if (off || q.error?.status === 403) return null;
  const d = q.data;
  const refresh = () => run("refresh", () => api(`${path}/refresh`, { method: "POST" }), "Insights refreshed").catch(() => null);
  const apply = (a) => run(a.id, () => api(`${path}/actions/${a.id}/apply`, { method: "POST", body: {} }), (r) => r?.message || (a.type === "visit" ? "Visit scheduled" : "Follow-up created")).catch(() => null);

  return (
    <Card
      testId="customer-insights-card"
      title={<span className="flex items-center gap-2"><Sparkles className="h-4 w-4 text-primary" /> AI insights</span>}
      action={!d?.empty ? <Button size="sm" variant="ghost" onClick={refresh} disabled={!!busy || q.isLoading} data-testid="customer-insights-refresh">{busy === "refresh" ? <Spinner /> : <RefreshCw className="h-3.5 w-3.5" />} Refresh</Button> : null}
    >
      {q.isLoading ? <Loading rows={3} /> : q.error ? <ErrorBox error={q.error} /> : d?.empty ? (
        <Empty title={d.message || "Not enough history for insights yet"} testId="customer-insights-empty" />
      ) : d ? (
        <div className="space-y-4">
          {d.relationship_status ? <Chip tone={REL_TONE[d.relationship_status] || "info"} data-testid="customer-insights-status">{d.relationship_status}</Chip> : null}
          <p className="text-sm leading-relaxed" data-testid="customer-insights-summary">{d.summary}</p>
          {d.requirements?.length ? (
            <div>
              <p className="mb-1.5 text-[11px] font-bold uppercase tracking-wider text-muted-foreground">Requirements</p>
              <ul className="list-disc space-y-1 pl-5 text-sm" data-testid="customer-insights-requirements">{d.requirements.map((r) => <li key={r}>{r}</li>)}</ul>
            </div>
          ) : null}
          {d.actions?.length ? (
            <div className="space-y-2">
              <p className="text-[11px] font-bold uppercase tracking-wider text-muted-foreground">Recommended next actions</p>
              {d.actions.slice(0, 3).map((a) => {
                const done = (d.applied || []).includes(a.id);
                return (
                  <div key={a.id} className="rounded-lg border border-border p-3" data-testid={`customer-insights-action-${a.id}`}>
                    <p className="text-sm font-semibold">{a.title}</p>
                    <p className="text-xs text-muted-foreground">{a.reason}</p>
                    <Button size="sm" variant={done ? "ghost" : "outline"} className="mt-2" disabled={done || !!busy} onClick={() => apply(a)} data-testid={`customer-insights-apply-${a.id}`}>
                      {busy === a.id ? <Spinner /> : a.type === "visit" ? <CalendarPlus className="h-3.5 w-3.5" /> : <ListPlus className="h-3.5 w-3.5" />}
                      {done ? "Added" : a.type === "visit" ? "Schedule visit" : "Create follow-up"}
                    </Button>
                  </div>
                );
              })}
            </div>
          ) : null}
          {d.generated_at ? <p className="text-[11px] text-muted-foreground">Generated {new Date(d.generated_at).toLocaleString("en-IN")}{d.stale ? " · may be out of date — Refresh" : ""}</p> : null}
        </div>
      ) : null}
    </Card>
  );
}
