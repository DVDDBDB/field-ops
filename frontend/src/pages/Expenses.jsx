import { useState } from "react";
import { FileDown, FileSpreadsheet, Wallet } from "lucide-react";
import { toast } from "sonner";
import { api, download, qs } from "@/lib/api";
import { useApi, useEmployees, useFilters, useRun, useToday } from "@/lib/hooks";
import { useSession } from "@/lib/auth";
import { dayLabel } from "@/lib/fmt";
import { Chip, DemoBadge, Empty, ErrorBox, Field, Kv, Loading, Modal, PageHeader, Segmented, Select, Spinner } from "@/components/common";
import { FilterBar, RangeControl } from "@/components/filters";
import { DateRangeInputs } from "@/components/DateInput";
import { DecideButtons, inr, REQ_TONE } from "@/components/Decisions";
import { AuthImage } from "@/components/AuthImage";
import { Button } from "@/components/ui/button";

const STATUSES = [["submitted", "Submitted"], ["approved", "Approved"], ["rejected", "Rejected"], ["paid", "Paid"]];

function Detail({ x, onClose }) {
  const s = useSession();
  const { busy, run } = useRun();
  const today = useToday();
  const [ref, setRef] = useState("");
  const [date, setDate] = useState(today);
  const [zoom, setZoom] = useState(null);
  if (!x) return null;
  const isAdmin = ["super_admin", "admin"].includes(s.user.role);
  return (
    <Modal open onOpenChange={(o) => !o && onClose()} title={`${x.type} · ${x.employee?.name}`} description={dayLabel(x.date)} testId="expense-detail-dialog" className="sm:max-w-xl">
      <div className="flex flex-wrap gap-2">
        <Chip tone={REQ_TONE[x.status] || "neutral"} className="capitalize" data-testid="expense-detail-status">{x.status}</Chip>
        {x.over_limit ? <Chip tone="error" plain data-testid="expense-over-limit">Over policy limit</Chip> : null}
        <DemoBadge show={x.is_demo} />
      </div>
      <div className="grid grid-cols-2 gap-4">
        <Kv label="Claimed" testId="expense-detail-amount">{inr(x.amount)}</Kv>
        <Kv label="Approved">{x.approved_amount != null ? inr(x.approved_amount) : "—"}</Kv>
        {x.km ? <Kv label="Travel">{`${x.km} km × ${inr(x.rate)}/km (${x.travel_mode === "car" ? "Car" : "Two-wheeler"})`}</Kv> : null}
        {x.limit != null ? <Kv label="Daily limit">{inr(x.limit)}</Kv> : null}
        <Kv label="Notes">{x.notes || "—"}</Kv>
        {x.reduce_reason ? <Kv label="Reduced because">{x.reduce_reason}</Kv> : null}
        {x.comment ? <Kv label="Comment">{x.comment}</Kv> : null}
        {x.paid_ref ? <Kv label="Paid" testId="expense-detail-paid">{`${x.paid_ref}${x.paid_date ? ` · ${dayLabel(x.paid_date)}` : ""}`}</Kv> : null}
      </div>
      <div>
        <p className="mb-1.5 text-xs font-semibold text-muted-foreground">Receipt</p>
        {x.receipt_file_id ? <AuthImage fileId={x.receipt_file_id} alt="Receipt" className="max-h-64 w-full" onClick={setZoom} testId="expense-receipt" /> : <p className="text-sm text-muted-foreground">No receipt attached</p>}
      </div>
      {x.status === "submitted" ? <DecideButtons kind="expenses" item={x} testPrefix="expense" /> : null}
      {x.status === "approved" && isAdmin ? (
        <div className="grid grid-cols-[1fr_160px_auto] items-end gap-2 rounded-xl border border-border p-3" data-testid="expense-paid-form">
          <Field label="Payment reference" htmlFor="paid-ref"><input id="paid-ref" className="fp-input" value={ref} onChange={(e) => setRef(e.target.value)} data-testid="expense-paid-reference" /></Field>
          <Field label="Paid on" htmlFor="paid-date"><input id="paid-date" type="date" className="fp-input" value={date} onChange={(e) => setDate(e.target.value)} data-testid="expense-paid-date" /></Field>
          <Button disabled={!ref.trim() || !date || !!busy} onClick={() => run("paid", () => api(`/expenses/${x.id}/paid`, { method: "POST", body: { reference: ref, paid_date: date } }), "Marked paid").then(onClose).catch(() => null)} data-testid="expense-mark-paid-button">{busy ? <Spinner /> : <Wallet className="h-4 w-4" />} Mark paid</Button>
        </div>
      ) : null}
      <Modal open={!!zoom} onOpenChange={(o) => !o && setZoom(null)} title="Receipt" className="sm:max-w-3xl">{zoom ? <img src={zoom} alt="Receipt" className="max-h-[75vh] w-full object-contain" /> : null}</Modal>
    </Modal>
  );
}

function Report() {
  const f = useFilters({ range: "month" });
  const emps = useEmployees();
  const [busy, setBusy] = useState(null);
  const custom = f.get("range") === "custom";
  const params = qs({ range: f.get("range"), from: custom ? f.get("from") : "", to: custom ? f.get("to") : "", employee_id: f.get("employee_id") });
  const q = useApi(!custom || (f.get("from") && f.get("to")) ? `/reports/expenses?${params}` : null);
  const r = q.data;
  const exp = async (fmt) => { setBusy(fmt); try { toast.success(`Downloaded ${await download(`/reports/expenses?${params}&format=${fmt}`, `expenses.${fmt}`)}`); } catch (e) { toast.error(e.message); } finally { setBusy(null); } };
  return (
    <div className="space-y-4" data-testid="expense-report">
      <FilterBar>
        <RangeControl f={f} testId="expense-report-range" />
        <Select id="expense-report-employee" data-testid="expense-report-employee" className="h-9 w-[180px]" value={f.get("employee_id")} onChange={(v) => f.set({ employee_id: v })} placeholder="All employees" options={(emps.data?.items || []).map((u) => [u.id, u.name])} />
        <div className="ml-auto flex gap-2">
          <Button variant="outline" size="sm" onClick={() => exp("pdf")} disabled={!r || !!busy} data-testid="expense-report-pdf">{busy === "pdf" ? <Spinner /> : <FileDown className="h-4 w-4" />} Export PDF</Button>
          <Button variant="outline" size="sm" onClick={() => exp("xlsx")} disabled={!r || !!busy} data-testid="expense-report-excel">{busy === "xlsx" ? <Spinner /> : <FileSpreadsheet className="h-4 w-4" />} Export Excel</Button>
        </div>
      </FilterBar>
      {r?.by_status ? (
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4" data-testid="expense-report-status-totals">
          {STATUSES.map(([k, l]) => (
            <div key={k} className="fp-card p-4" data-testid={`expense-report-status-${k}`}>
              <p className="text-xs font-semibold text-muted-foreground">{l}</p>
              <p className="text-xl font-bold tabular-nums">{inr(r.by_status[k] || 0)}</p>
            </div>
          ))}
        </div>
      ) : null}
      <div className="fp-card overflow-x-auto">
        {q.isLoading ? <Loading /> : !r?.rows?.length ? <Empty title="No expenses in this range" /> : (
          <table className="w-full">
            <thead><tr>{r.columns.map(([k, l]) => <th key={k} className="fp-th">{l}</th>)}</tr></thead>
            <tbody className="divide-y divide-border">{r.rows.map((row, i) => <tr key={i}>{r.columns.map(([k]) => <td key={k} className="fp-td">{String(row[k] ?? "—")}</td>)}</tr>)}</tbody>
            {r.totals ? <tfoot><tr className="bg-muted font-bold">{r.columns.map(([k], j) => <td key={k} className="fp-td" data-testid={`expense-report-total-${k}`}>{j === 0 ? r.totals[k] ?? "Total" : r.totals[k] ?? ""}</td>)}</tr></tfoot> : null}
          </table>
        )}
      </div>
    </div>
  );
}

export default function Expenses() {
  const f = useFilters({ view: "list" });
  const q = useApi(`/expenses?mine=false${f.get("status") ? `&status=${f.get("status")}` : ""}`);
  const emps = useEmployees();
  const all = q.data?.items || [];
  const types = [...new Set(all.map((x) => x.type))];
  const items = all.filter((x) => (!f.get("employee_id") || x.employee?.id === f.get("employee_id")) && (!f.get("type") || x.type === f.get("type")) && (!f.get("from") || x.date >= f.get("from")) && (!f.get("to") || x.date <= f.get("to")));
  const sel = all.find((x) => x.id === f.get("id"));
  return (
    <div data-testid="expenses-page">
      <PageHeader title="Expenses" subtitle="Claims, approvals and payouts">
        <Segmented value={f.get("view")} onChange={(v) => f.set({ view: v })} testId="expenses-view" options={[["list", "Claims"], ["report", "Expense report"]]} />
      </PageHeader>
      {f.get("view") === "report" ? <Report /> : (
        <>
          <FilterBar>
            <Select id="expenses-employee" data-testid="expenses-employee-filter" className="h-9 w-[170px]" value={f.get("employee_id")} onChange={(v) => f.set({ employee_id: v })} placeholder="All employees" options={(emps.data?.items || []).map((u) => [u.id, u.name])} />
            <Select id="expenses-status" data-testid="expenses-status-filter" className="h-9 w-[140px]" value={f.get("status")} onChange={(v) => f.set({ status: v })} placeholder="All statuses" options={STATUSES} />
            <Select id="expenses-type" data-testid="expenses-type-filter" className="h-9 w-[140px]" value={f.get("type")} onChange={(v) => f.set({ type: v })} placeholder="All types" options={types.map((t) => [t, t])} />
            <DateRangeInputs from={f.get("from")} to={f.get("to")} onChange={f.set} idPrefix="expenses" fromTestId="expenses-from-input" toTestId="expenses-to-input" />
          </FilterBar>
          <ErrorBox error={q.error} />
          <div className="fp-card mt-4 overflow-x-auto">
            {q.isLoading ? <Loading /> : !items.length ? <Empty title="No expenses match" /> : (
              <table className="w-full" data-testid="expenses-table">
                <thead><tr>{["Date", "Employee", "Type", "Claimed", "Approved", "Flags", "Status", ""].map((h, i) => <th key={i} className="fp-th">{h}</th>)}</tr></thead>
                <tbody className="divide-y divide-border">
                  {items.map((x) => (
                    <tr key={x.id} onClick={() => f.set({ id: x.id })} className="cursor-pointer hover:bg-muted/40" data-testid={`expense-row-${x.id}`}>
                      <td className="fp-td whitespace-nowrap">{dayLabel(x.date)}</td>
                      <td className="fp-td"><span className="flex items-center gap-2 font-semibold">{x.employee?.name} <DemoBadge show={x.is_demo} /></span></td>
                      <td className="fp-td">{x.type}{x.km ? <span className="block text-xs text-muted-foreground">{x.km} km</span> : null}</td>
                      <td className="fp-td tabular-nums">{inr(x.amount)}</td>
                      <td className="fp-td tabular-nums">{x.approved_amount != null ? inr(x.approved_amount) : "—"}</td>
                      <td className="fp-td">{x.over_limit ? <Chip tone="error" plain>Over policy limit</Chip> : null}</td>
                      <td className="fp-td"><Chip tone={REQ_TONE[x.status] || "neutral"} className="capitalize">{x.status}</Chip></td>
                      <td className="fp-td" onClick={(e) => e.stopPropagation()}>{x.status === "submitted" ? <DecideButtons kind="expenses" item={x} testPrefix="expenses" /> : null}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </>
      )}
      <Detail key={sel?.id || "none"} x={sel} onClose={() => f.set({ id: "" })} />
    </div>
  );
}
