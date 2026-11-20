import { useState } from "react";
import { Check, X } from "lucide-react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { queryClient } from "@/lib/query";
import { Field, Modal, Spinner } from "@/components/common";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";

export const REQ_TONE = { pending: "warning", submitted: "warning", approved: "success", rejected: "error", cancelled: "neutral", paid: "info" };
export const inr = (n) => (n == null ? "—" : `₹${Number(n).toLocaleString("en-IN", { maximumFractionDigits: 2 })}`);

/** Approve / reject buttons → one dialog (comment; expenses can approve a reduced amount with a reason). 2 clicks max. */
export function DecideButtons({ kind, item, testPrefix }) {
  const [mode, setMode] = useState(null);
  const [comment, setComment] = useState("");
  const [amount, setAmount] = useState("");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const open = (m) => { setMode(m); setComment(""); setAmount(item.amount ?? ""); setReason(""); };
  const reduced = kind === "expenses" && mode === "approve" && amount !== "" && Number(amount) !== Number(item.amount);
  const submit = async () => {
    setBusy(true);
    try {
      const body = { decision: mode, comment };
      if (reduced) Object.assign(body, { approved_amount: Number(amount), reduce_reason: reason });
      await api(`/${kind}/${item.id}/decide`, { method: "POST", body });
      toast.success(mode === "approve" ? (reduced ? `Approved ${inr(amount)}` : "Approved") : "Rejected");
      queryClient.invalidateQueries();
      setMode(null);
    } catch (e) {
      toast.error(e.message);
    } finally {
      setBusy(false);
    }
  };
  return (
    <>
      <div className="flex gap-1.5">
        <Button size="sm" onClick={(e) => { e.stopPropagation(); open("approve"); }} data-testid={`${testPrefix}-approve-${item.id}`}><Check className="h-3.5 w-3.5" /> Approve</Button>
        <Button size="sm" variant="outline" onClick={(e) => { e.stopPropagation(); open("reject"); }} data-testid={`${testPrefix}-reject-${item.id}`}><X className="h-3.5 w-3.5" /> Reject</Button>
      </div>
      <Modal open={!!mode} onOpenChange={(o) => !o && setMode(null)} title={`${mode === "approve" ? "Approve" : "Reject"} ${item.employee?.name || ""}`} testId={`${testPrefix}-decide-dialog`}
        footer={<Button onClick={submit} disabled={busy || (reduced && !reason.trim())} variant={mode === "reject" ? "destructive" : "default"} data-testid={`${testPrefix}-decide-submit`}>{busy ? <Spinner /> : null} {mode === "approve" ? "Approve" : "Reject"}</Button>}>
        {kind === "expenses" && mode === "approve" ? (
          <div className="grid grid-cols-2 gap-3">
            <Field label={`Approved amount (claimed ${inr(item.amount)})`} htmlFor="decide-amount">
              <input id="decide-amount" type="number" min={0} step="0.01" className="fp-input" value={amount} onChange={(e) => setAmount(e.target.value)} data-testid={`${testPrefix}-decide-amount`} />
            </Field>
            {reduced ? <Field label="Reason for reducing" htmlFor="decide-reason"><input id="decide-reason" className="fp-input" value={reason} onChange={(e) => setReason(e.target.value)} data-testid={`${testPrefix}-decide-reason`} /></Field> : null}
          </div>
        ) : null}
        <Field label="Comment (optional)" htmlFor="decide-comment">
          <Textarea id="decide-comment" rows={3} value={comment} onChange={(e) => setComment(e.target.value)} data-testid={`${testPrefix}-decide-comment`} />
        </Field>
      </Modal>
    </>
  );
}
