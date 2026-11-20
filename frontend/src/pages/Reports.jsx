import { useState } from "react";
import { FileDown, FileSpreadsheet } from "lucide-react";
import { toast } from "sonner";
import { download, qs } from "@/lib/api";
import { useApi, useFilters, useScopeParams } from "@/lib/hooks";
import { DemoBadge, Empty, ErrorBox, Loading, PageHeader, Spinner } from "@/components/common";
import { FilterBar, FocusNotice, RangeControl, ScopeFilters } from "@/components/filters";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

const KINDS = [
  ["attendance", "Attendance", "attendance"],
  ["visits-employee", "Visits by employee", "visits", "employee"],
  ["visits-customer", "Visits by customer", "visits", "customer"],
  ["visits-supervisor", "Visits by supervisor", "visits", "supervisor"],
  ["follow-ups", "Follow-ups", "follow-ups"],
  ["travel", "Travel", "travel"],
  ["visit-forms", "Visit custom forms", "visit-forms"],
];
const LABELS = { today: "Daily", week: "Weekly", month: "Monthly", custom: "Custom" };

export default function Reports() {
  const f = useFilters({ kind: "visits-employee", range: "month" });
  const scope = useScopeParams(f);
  const [busy, setBusy] = useState(null);
  const kind = KINDS.find((k) => k[0] === f.get("kind")) || KINDS[1];
  const custom = f.get("range") === "custom";
  const ready = !custom || (f.get("from") && f.get("to"));
  const params = qs({ range: f.get("range"), from: custom ? f.get("from") : "", to: custom ? f.get("to") : "", group_by: kind[3], ...scope });
  const q = useApi(ready ? `/reports/${kind[2]}?${params}` : null);
  const r = q.data;
  const cols = r?.columns || [];

  // REQ-274: export exactly the filtered report; the backend renders the same rows/totals.
  const exp = async (format) => {
    setBusy(format);
    try {
      const name = await download(`/reports/${kind[2]}?${params}&format=${format}`, `${kind[0]}.${format}`);
      toast.success(`Downloaded ${name}`);
    } catch (e) {
      toast.error(e.message);
    } finally {
      setBusy(null);
    }
  };

  return (
    <div data-testid="reports-page">
      <PageHeader
        title="Reports"
        subtitle="Daily, weekly, monthly or custom ranges — only data inside your scope"
        actions={
          <>
            <Button variant="outline" onClick={() => exp("pdf")} disabled={!r || !!busy} data-testid="reports-export-pdf-button">{busy === "pdf" ? <Spinner /> : <FileDown className="h-4 w-4" />} Export PDF</Button>
            <Button variant="outline" onClick={() => exp("xlsx")} disabled={!r || !!busy} data-testid="reports-export-excel-button">{busy === "xlsx" ? <Spinner /> : <FileSpreadsheet className="h-4 w-4" />} Export Excel</Button>
          </>
        }
      >
        <div className="flex flex-wrap gap-1.5" role="tablist" data-testid="reports-kind-tabs">
          {KINDS.map(([k, l]) => (
            <button key={k} role="tab" aria-selected={kind[0] === k} onClick={() => f.set({ kind: k })} data-testid={`reports-kind-${k}`}
              className={cn("rounded-full border px-3.5 py-1.5 text-sm font-semibold transition-all", kind[0] === k ? "border-primary bg-primary text-primary-foreground shadow-sm" : "border-border bg-card text-muted-foreground hover:text-foreground")}>
              {l}
            </button>
          ))}
        </div>
        <FilterBar>
          <RangeControl f={f} labels={LABELS} testId="reports-range" />
          <ScopeFilters f={f} prefix="reports" />
          <FocusNotice />
        </FilterBar>
      </PageHeader>
      <ErrorBox error={q.error} onRetry={q.refetch} />
      <div className="fp-card overflow-hidden">
        {r ? (
          <div className="border-b border-border px-5 py-4" data-testid="report-header">
            <h2 className="font-bold" data-testid="report-title">{r.title}</h2>
            {(r.header || []).slice(1).map((h) => <p key={h} className="text-xs text-muted-foreground">{h}</p>)}
          </div>
        ) : null}
        {q.isLoading ? <Loading rows={8} /> : !r?.rows?.length ? <Empty title="No rows for this range" hint="Try another range or filter." /> : (
          <div className="max-h-[calc(100vh-380px)] overflow-auto">
            <table className="w-full" data-testid="report-table">
              <thead><tr>{cols.map(([k, l]) => <th key={k} className="fp-th whitespace-nowrap">{l}</th>)}</tr></thead>
              <tbody className="divide-y divide-border">
                {r.rows.map((row, i) => (
                  <tr key={i} className="hover:bg-muted/40" data-testid={`report-row-${i}`}>
                    {cols.map(([k], j) => (
                      <td key={k} className={cn("fp-td whitespace-nowrap", typeof row[k] === "number" && "tabular-nums")}>
                        {j === 0 ? <span className="flex items-center gap-2 font-semibold">{String(row[k] ?? "—")} <DemoBadge show={row.demo} /></span> : typeof row[k] === "boolean" ? (row[k] ? "Yes" : "—") : String(row[k] ?? "—")}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
              {r.totals ? (
                <tfoot>
                  <tr className="sticky bottom-0 border-t-2 border-border bg-muted font-bold" data-testid="report-totals">
                    {cols.map(([k], j) => <td key={k} className="fp-td tabular-nums" data-testid={`report-total-${k}`}>{j === 0 ? r.totals[k] ?? "Total" : r.totals[k] ?? ""}</td>)}
                  </tr>
                </tfoot>
              ) : null}
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
