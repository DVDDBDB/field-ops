import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { BellRing, ExternalLink, Sparkles, UserCog } from "lucide-react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { useApi, useEmployees } from "@/lib/hooks";
import { useSession } from "@/lib/auth";
import { queryClient } from "@/lib/query";
import { Banner, Card, Chip, Empty, Field, Loading, Modal, Select, Spinner } from "@/components/common";
import { Button } from "@/components/ui/button";

const TYPE = {
  escalation: ["Escalation", "error"],
  delayed: ["Delayed visit", "orange"],
  incomplete_report: ["Incomplete report", "warning"],
  overdue_follow_up: ["Overdue follow-up", "warning"],
  unproductive: ["Unproductive schedule", "info"],
};

export function linkTo(l) {
  if (!l) return null;
  if (l.type === "meeting") return `?visit=${l.id}`;
  if (l.type === "plan") return `/plans?employee=${l.id}${l.date ? `&date=${l.date}` : ""}`;
  if (l.type === "alert") return `/exceptions?alert=${l.id}`;
  if (l.type === "follow_up") return "/follow-ups?view=list";
  if (l.type === "customer") return `/customers/${l.id}`;
  if (l.type === "summary") return `/summaries?id=${l.id}`;
  return null;
}

function ReassignVisit({ item, onClose }) {
  const emps = useEmployees();
  const m = useApi(item ? `/meetings/${item.link.id}` : null);
  const [emp, setEmp] = useState("");
  const [conflict, setConflict] = useState(null);
  const [busy, setBusy] = useState(false);
  const save = async (assign_anyway = false) => {
    setBusy(true);
    try {
      const body = { date: m.data.date, start_time: m.data.start_time, employee_id: emp, assign_anyway, confirm_fixed: m.data.timing === "fixed" };
      const r = await api(`/web/visits/${item.link.id}/move`, { method: "POST", body });
      toast.success(`Reassigned to ${r.employee?.name}`);
      queryClient.invalidateQueries();
      onClose();
    } catch (e) {
      if (e.status === 409) setConflict(e.message);
      else toast.error(e.message);
    } finally {
      setBusy(false);
    }
  };
  return (
    <Modal open={!!item} onOpenChange={(o) => !o && onClose()} title={`Reassign: ${item?.title || ""}`} testId="attention-reassign-dialog"
      footer={<Button onClick={() => save(false)} disabled={!emp || !m.data || busy} data-testid="attention-reassign-save">{busy ? <Spinner /> : null} Reassign</Button>}>
      {m.isLoading ? <Loading rows={2} /> : null}
      <Field label="New employee" htmlFor="attention-reassign-employee">
        <Select id="attention-reassign-employee" data-testid="attention-reassign-employee" value={emp} onChange={setEmp} placeholder="Choose an employee" options={(emps.data?.items || []).filter((u) => u.id !== m.data?.employee?.id).map((u) => [u.id, u.name])} />
      </Field>
      {conflict ? (
        <div className="space-y-2">
          <Banner tone="warning" testId="attention-reassign-conflict">{conflict}</Banner>
          <Button variant="outline" onClick={() => save(true)} disabled={busy} data-testid="attention-reassign-anyway">Assign anyway</Button>
        </div>
      ) : null}
    </Modal>
  );
}

// REQ-310…314: ranked, deterministic items; AI only words them. Hidden when the assistant is turned off.
export function NeedsAttention() {
  const s = useSession();
  const navigate = useNavigate();
  const off = s.company?.ai_features?.assistant === false;
  const q = useApi(off ? null : "/assistant/needs-attention", { refetchInterval: 60000 });
  const [busy, setBusy] = useState(null);
  const [reassign, setReassign] = useState(null);
  if (off || q.error?.status === 403) return null;
  const items = q.data?.items || [];

  const remind = async (it) => {
    setBusy(it.id);
    try {
      const r = await api("/assistant/remind", { method: "POST", body: { employee_id: it.employee.id, item_id: it.id } });
      toast.success(r?.message || `Reminder sent to ${it.employee.name}`);
    } catch (e) {
      toast.error(e.message);
    } finally {
      setBusy(null);
    }
  };
  const open = (it) => {
    const to = linkTo(it.link);
    if (!to) return;
    if (to.startsWith("?")) navigate({ search: to });
    else navigate(to);
  };

  return (
    <Card title={<span className="flex items-center gap-2">Needs attention <span className="rounded-full bg-muted px-2 py-px text-xs tabular-nums" data-testid="needs-attention-count">{items.length}</span></span>} bodyClass="p-0" testId="needs-attention-panel" className="mt-6">
      {q.isLoading ? <Loading rows={3} /> : !items.length ? <Empty title={q.data?.message || "Nothing needs attention right now"} hint="Delayed visits, incomplete reports, unproductive schedules, missed deadlines and open escalations appear here." /> : (
        <ol className="divide-y divide-border">
          {items.map((it, i) => {
            const [label, tone] = TYPE[it.type] || [it.type, "neutral"];
            return (
              <li key={it.id} className="flex flex-wrap items-start gap-4 px-5 py-3.5" data-testid={`needs-attention-item-${i}`}>
                <span className="mt-0.5 w-5 text-right text-xs font-bold tabular-nums text-muted-foreground">{i + 1}</span>
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <Chip tone={tone} plain>{label}</Chip>
                    <p className="text-sm font-semibold" data-testid={`needs-attention-title-${i}`}>{it.title}</p>
                  </div>
                  <p className="mt-1 flex items-start gap-1.5 text-sm text-muted-foreground" data-testid={`needs-attention-line-${i}`}>
                    {it.ai ? <Sparkles className="mt-0.5 h-3.5 w-3.5 shrink-0 text-primary" aria-label="AI wording" /> : null}
                    {it.line}
                  </p>
                </div>
                <div className="flex shrink-0 gap-1.5">
                  {(it.actions || []).includes("open") ? <Button size="sm" variant="outline" onClick={() => open(it)} data-testid={`needs-attention-open-${i}`}><ExternalLink className="h-3.5 w-3.5" /> Open</Button> : null}
                  {(it.actions || []).includes("reassign") ? <Button size="sm" variant="outline" onClick={() => setReassign(it)} data-testid={`needs-attention-reassign-${i}`}><UserCog className="h-3.5 w-3.5" /> Reassign</Button> : null}
                  {(it.actions || []).includes("remind") ? <Button size="sm" variant="outline" disabled={busy === it.id} onClick={() => remind(it)} data-testid={`needs-attention-remind-${i}`}>{busy === it.id ? <Spinner className="h-3.5 w-3.5" /> : <BellRing className="h-3.5 w-3.5" />} Remind employee</Button> : null}
                </div>
              </li>
            );
          })}
        </ol>
      )}
      <ReassignVisit item={reassign} onClose={() => setReassign(null)} />
    </Card>
  );
}
