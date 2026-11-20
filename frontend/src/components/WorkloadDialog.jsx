import { useState } from "react";
import { ArrowRight, Check, Shuffle } from "lucide-react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { queryClient } from "@/lib/query";
import { dayLabel } from "@/lib/fmt";
import { Banner, Chip, Empty, ErrorBox, Loading, Modal, Spinner } from "@/components/common";
import { Button } from "@/components/ui/button";

const movesOf = (r) => r.moves.map((m) => ({ meeting_id: m.meeting_id, to_employee_id: r.to.id }));

function Recommendation({ r, onReview, busy }) {
  return (
    <li className="rounded-xl border border-border p-4 transition-colors hover:border-ring/40" data-testid={`workload-rec-${r.id}`}>
      <p className="text-sm font-semibold leading-snug" data-testid={`workload-line-${r.id}`}>{r.line}</p>
      <div className="mt-2 flex flex-wrap items-center gap-1.5 text-xs text-muted-foreground">
        <Chip plain tone="orange">{r.from.name} · {r.from.visits} visits{r.from.on_leave ? " · on leave" : ""}</Chip>
        <ArrowRight className="h-3.5 w-3.5" />
        <Chip plain tone="success">{r.to.name} · {r.to.visits} visits</Chip>
        {r.km_closer ? <Chip plain tone="info">{r.km_closer} km closer</Chip> : null}
      </div>
      <p className="mt-2 text-xs text-muted-foreground">{r.moves.map((m) => `${m.start_time} ${m.customer}`).join(" · ")}</p>
      <div className="mt-3 flex justify-end">
        <Button size="sm" onClick={() => onReview(r)} disabled={busy} data-testid={`workload-apply-${r.id}`}>{busy ? <Spinner /> : <Shuffle className="h-3.5 w-3.5" />} Apply</Button>
      </div>
    </li>
  );
}

function ConfirmView({ changes, error, busy, onBack, onConfirm }) {
  return (
    <div className="space-y-3" data-testid="workload-confirm">
      <p className="text-sm text-muted-foreground">These exact reassignments will run with the normal assignment rules.</p>
      <ul className="divide-y divide-border rounded-xl border border-border">
        {changes.map((c) => (
          <li key={c.meeting_id} className="px-4 py-2.5" data-testid={`workload-change-${c.meeting_id}`}>
            <p className="text-sm font-semibold">{c.time} · {c.customer}</p>
            <p className={c.allowed ? "text-xs text-muted-foreground" : "text-xs font-medium text-[var(--c-error)]"}>{c.allowed ? `${c.from || "Unassigned"} → ${c.to}` : c.reason}</p>
          </li>
        ))}
      </ul>
      {error ? <Banner tone="error" testId="workload-error">{error}</Banner> : null}
      <div className="flex justify-end gap-2">
        <Button variant="outline" onClick={onBack} data-testid="workload-back-button">Back</Button>
        <Button onClick={onConfirm} disabled={busy || !changes.some((c) => c.allowed)} data-testid="workload-confirm-button">{busy ? <Spinner /> : <Check className="h-4 w-4" />} Confirm and reassign</Button>
      </div>
    </div>
  );
}

/** REQ-373…377: deterministic workload recommendations for tomorrow → preview → confirm. */
export function WorkloadDialog({ open, onOpenChange }) {
  const q = useApi(open ? "/workload?date=tomorrow" : null);
  const [rec, setRec] = useState(null);
  const [changes, setChanges] = useState(null);
  const [busy, setBusy] = useState(null);
  const [error, setError] = useState(null);
  const close = (o) => { if (!o) { setRec(null); setChanges(null); setError(null); } onOpenChange(o); };
  const review = async (r) => {
    setBusy(r.id);
    setError(null);
    try {
      const p = await api("/workload/apply", { method: "POST", body: { moves: movesOf(r), confirm: false } });
      setRec(r);
      setChanges(p.changes);
    } catch (e) {
      toast.error(e.message);
    } finally {
      setBusy(null);
    }
  };
  const confirm = async () => {
    setBusy("confirm");
    setError(null);
    try {
      const r = await api("/workload/apply", { method: "POST", body: { moves: movesOf(rec), confirm: true } });
      toast.success(r.message);
      setRec(null);
      setChanges(null);
      await queryClient.invalidateQueries();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(null);
    }
  };
  const d = q.data;
  return (
    <Modal open={open} onOpenChange={close} title="Balance workload" description={d ? `Tomorrow · ${dayLabel(d.date)}` : "Tomorrow"} testId="workload-dialog" className="sm:max-w-2xl">
      {rec && changes ? (
        <ConfirmView changes={changes} error={error} busy={busy === "confirm"} onBack={() => { setRec(null); setChanges(null); }} onConfirm={confirm} />
      ) : (
        <>
          <ErrorBox error={q.error} onRetry={q.refetch} />
          {q.isLoading ? <Loading rows={3} /> : d && !d.items.length ? (
            <Empty title={d.message || "Workload looks balanced for this day"} testId="workload-empty" />
          ) : (
            <ul className="space-y-3" data-testid="workload-list">
              {(d?.items || []).map((r) => <Recommendation key={r.id} r={r} onReview={review} busy={busy === r.id} />)}
            </ul>
          )}
          <p className="text-xs text-muted-foreground">Fixed meetings are never moved. Nothing changes until you confirm.</p>
        </>
      )}
    </Modal>
  );
}
