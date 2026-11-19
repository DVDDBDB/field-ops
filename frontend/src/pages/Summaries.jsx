import { Sparkles } from "lucide-react";
import { useApi, useFilters } from "@/lib/hooks";
import { Banner, Card, Empty, ErrorBox, Loading, PageHeader, Segmented } from "@/components/common";
import { cn } from "@/lib/utils";

const KINDS = [["", "All"], ["daily", "Daily"], ["team", "Team"], ["briefing", "AI briefing"], ["weekly", "Weekly"]];
const LABEL = (k) => k.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());
const fmt = (v) => (v == null ? "—" : typeof v === "boolean" ? (v ? "Yes" : "No") : typeof v === "object" ? null : String(v));

function Stats({ stats }) {
  const flat = Object.entries(stats || {}).filter(([, v]) => fmt(v) !== null && fmt(v) !== undefined);
  const lists = Object.entries(stats || {}).filter(([, v]) => Array.isArray(v) && v.length && typeof v[0] === "object");
  return (
    <>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4" data-testid="summary-stats">
        {flat.map(([k, v]) => (
          <div key={k} className="rounded-xl bg-muted/60 p-3">
            <p className="text-lg font-bold tabular-nums">{fmt(v)}</p>
            <p className="text-[11px] font-semibold text-muted-foreground">{LABEL(k)}</p>
          </div>
        ))}
      </div>
      {lists.map(([k, v]) => (
        <div key={k} data-testid={`summary-list-${k}`}>
          <p className="mb-1.5 text-[11px] font-bold uppercase tracking-wider text-muted-foreground">{LABEL(k)}</p>
          <Rows rows={v} />
        </div>
      ))}
    </>
  );
}

function Rows({ rows }) {
  if (!rows?.length) return null;
  const cols = Object.keys(rows[0]).filter((k) => !k.endsWith("_id") && k !== "minutes_worked");
  const order = cols.includes("employee") ? ["employee", ...cols.filter((c) => c !== "employee")] : cols;
  return (
    <div className="overflow-x-auto rounded-xl border border-border">
      <table className="w-full">
        <thead><tr>{order.map((c) => <th key={c} className="fp-th whitespace-nowrap">{LABEL(c)}</th>)}</tr></thead>
        <tbody className="divide-y divide-border">
          {rows.map((r, i) => <tr key={i}>{order.map((c) => <td key={c} className={cn("fp-td whitespace-nowrap", c === "employee" && "font-semibold")}>{fmt(r[c]) ?? "—"}</td>)}</tr>)}
        </tbody>
      </table>
    </div>
  );
}

function Detail({ id }) {
  const q = useApi(`/summaries/${id}`);
  const d = q.data;
  if (q.isLoading) return <Loading rows={6} />;
  if (q.error) return <ErrorBox error={q.error} />;
  return (
    <Card testId="summary-detail" title={d.title} bodyClass="min-w-0 space-y-5 p-5" className="min-w-0">
      <p className="text-sm text-muted-foreground">{d.kind_label} · sent {d.date} {d.time} · {d.headline}</p>
      <Stats stats={d.stats} />
      {d.rows?.length ? <div data-testid="summary-rows"><Rows rows={d.rows} /></div> : null}
      {d.ai_text ? (
        <div className="rounded-xl bg-accent p-4" data-testid="summary-ai-text">
          <p className="mb-2 flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-primary"><Sparkles className="h-3.5 w-3.5" /> AI briefing</p>
          <p className="whitespace-pre-wrap text-sm leading-relaxed">{d.ai_text}</p>
        </div>
      ) : null}
      {d.ai_note ? <Banner tone="warning" testId="summary-ai-note">{d.ai_note}</Banner> : null}
    </Card>
  );
}

export default function Summaries() {
  const f = useFilters({});
  const kind = f.get("kind");
  const q = useApi(`/summaries${kind ? `?kind=${kind}` : ""}`);
  const items = q.data?.items || [];
  const id = f.get("id") || items[0]?.id;
  return (
    <div data-testid="summaries-page">
      <PageHeader title="Summaries" subtitle="Daily, team, end-of-day AI briefing and weekly management summaries sent to you">
        <Segmented value={kind} onChange={(v) => f.set({ kind: v, id: "" })} options={KINDS} testId="summaries-kind" />
      </PageHeader>
      <ErrorBox error={q.error} onRetry={q.refetch} />
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-[360px_minmax(0,1fr)]">
        <div className="fp-card max-h-[calc(100vh-220px)] overflow-y-auto" data-testid="summaries-list">
          {q.isLoading ? <Loading /> : !items.length ? <Empty title="No summaries yet" hint="Summaries arrive after the working day ends and every Monday morning." /> : (
            <ul className="divide-y divide-border">
              {items.map((s) => (
                <li key={s.id}>
                  <button onClick={() => f.set({ id: s.id })} className={cn("w-full px-5 py-3.5 text-left transition-colors hover:bg-muted/60", id === s.id && "bg-accent")} data-testid={`summary-item-${s.id}`}>
                    <p className="text-[11px] font-bold uppercase tracking-wider text-muted-foreground">{s.kind_label}</p>
                    <p className="text-sm font-semibold">{s.title}</p>
                    <p className="text-xs text-muted-foreground">{s.headline} · {s.date} {s.time}</p>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
        {id ? <Detail key={id} id={id} /> : <div className="fp-card"><Empty title="Pick a summary" /></div>}
      </div>
    </div>
  );
}
