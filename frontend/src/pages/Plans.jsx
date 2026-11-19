import { useState } from "react";
import { ArrowDown, ArrowUp, Check, HelpCircle, Lock, MessageSquareWarning, Zap } from "lucide-react";
import { api } from "@/lib/api";
import { useSession } from "@/lib/auth";
import { useApi, useEmployees, useFilters, useRun, useSupervisorScope, useTeamFilter, useToday } from "@/lib/hooks";
import { addDays, dayLabel } from "@/lib/fmt";
import { Banner, Card, Chip, Empty, ErrorBox, Field, Kv, Loading, Modal, PageHeader, PriorityChip, Segmented, Select, Spinner, StatusChip } from "@/components/common";
import { FocusNotice } from "@/components/filters";
import { DateInput } from "@/components/DateInput";
import { PredictionPanel } from "@/components/PredictionPanel";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";

const planTone = (s) => (s === "changes_requested" ? "error" : s?.startsWith("approved") ? "success" : s === "submitted" ? "warning" : "neutral");

function PlanView({ employee, date, today }) {
  const base = `/plans/${employee}/${date}`;
  const q = useApi(base);
  const { busy, run: runRaw } = useRun();
  const run = (...a) => runRaw(...a).then(() => true, () => false);
  const [changes, setChanges] = useState(false);
  const [comment, setComment] = useState("");
  const ai = useSession()?.company?.ai_features || {};
  const p = q.data;
  if (q.isLoading) return <Loading rows={6} />;
  if (q.error) return <ErrorBox error={q.error} onRetry={q.refetch} />;
  if (!p) return null;
  const ids = p.stops.map((s) => s.meeting.id);
  const reorder = (i, d) => {
    const n = [...ids];
    [n[i], n[i + d]] = [n[i + d], n[i]];
    run("order", () => api(`${base}/order`, { method: "PUT", body: { meeting_ids: n } }), "Order updated");
  };
  const t = p.totals;

  return (
    <div className="space-y-4" data-testid="plan-view">
      <Card bodyClass="p-5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h2 className="text-lg font-bold" data-testid="plan-employee-name">{p.employee.name}</h2>
            <p className="text-sm text-muted-foreground">{dayLabel(p.date, { weekday: "long", day: "numeric", month: "long" })} · starts {p.start_time} · {p.origin?.label}</p>
          </div>
          <div className="flex flex-col items-end gap-1">
            <Chip tone={planTone(p.status)} data-testid="plan-status">{p.status_label}</Chip>
            {p.update_note ? <span className="text-xs text-muted-foreground" data-testid="plan-update-note">{p.update_note}</span> : null}
          </div>
        </div>
        {p.approval?.comment ? <div className="mt-3"><Banner tone="warning" testId="plan-approval-comment">{p.approval.by.name}: {p.approval.comment}</Banner></div> : null}
        <div className="mt-5 flex flex-wrap items-end gap-4">
          <div>
            <p className="mb-1.5 text-xs font-semibold text-muted-foreground">Travel mode</p>
            <Segmented size="sm" value={p.travel_mode} onChange={(v) => run("patch", () => api(base, { method: "PATCH", body: { travel_mode: v } }))} testId="plan-travel" options={[["car", "Car"], ["two_wheeler", "Two-wheeler"]]} />
          </div>
          <div>
            <p className="mb-1.5 text-xs font-semibold text-muted-foreground">Optimise for</p>
            <Segmented size="sm" value={p.mode} onChange={(v) => run("patch", () => api(base, { method: "PATCH", body: { mode: v } }))} testId="plan-mode" options={[["shortest", "Shortest"], ["fastest", "Fastest"], ["balanced", "Balanced"]]} />
          </div>
          <Button onClick={() => run("opt", () => api(`${base}/optimise`, { method: "POST", body: { mode: p.mode } }), "Plan optimised")} disabled={!!busy || !p.stops.length} data-testid="plan-optimise-button">
            {busy === "opt" ? <Spinner /> : <Zap className="h-4 w-4" />} Optimise
          </Button>
          {p.optimised ? <span className="text-xs text-muted-foreground" data-testid="plan-optimiser-label">{p.optimised.label} · {p.optimised.mode}</span> : null}
          {p.optimised && ai.why_order !== false ? (
            <Button variant="ghost" onClick={() => run("why", () => api(`${base}/why`, { method: "POST" }))} disabled={!!busy} data-testid="plan-why-button">
              {busy === "why" ? <Spinner /> : <HelpCircle className="h-4 w-4" />} Why this order
            </Button>
          ) : null}
        </div>
        {date === today ? <div className="mt-4"><PredictionPanel employeeId={employee} /></div> : null}
        {p.route_error ? <div className="mt-4"><Banner tone="warning" testId="plan-route-error">{p.route_error}</Banner></div> : null}
        {t ? (
          <div className="mt-4 grid grid-cols-2 gap-4 rounded-xl bg-muted/50 p-4 md:grid-cols-5" data-testid="plan-totals">
            <Kv label="Distance">{t.km} km</Kv>
            <Kv label="Driving">{t.drive_min} min</Kv>
            <Kv label="On site">{t.site_min} min</Kv>
            <Kv label="Depart">{t.depart}</Kv>
            <Kv label="Day ends">{t.day_end}</Kv>
          </div>
        ) : null}
        {p.why ? <p className="mt-4 rounded-xl bg-accent p-4 text-sm" data-testid="plan-why-text">{p.why}</p> : null}
        {(p.conflicts || []).map((c, i) => <div key={i} className="mt-2"><Banner tone="error">{c}</Banner></div>)}
      </Card>

      <Card title={`Stops (${p.stops.length})`} bodyClass="p-0" testId="plan-stops">
        {!p.stops.length ? <Empty title="No visits in this plan" /> : (
          <ol className="divide-y divide-border">
            {p.stops.map((s, i) => (
              <li key={s.meeting.id} className="flex items-center gap-4 px-5 py-3" data-testid={`plan-stop-${s.meeting.id}`}>
                <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-primary text-xs font-bold text-primary-foreground">{s.position}</span>
                <div className="min-w-0 flex-1">
                  <p className="flex items-center gap-2 text-sm font-semibold">
                    {s.meeting.customer?.name}
                    {s.meeting.timing === "fixed" ? <Lock className="h-3.5 w-3.5 text-[var(--c-warning)]" aria-label="Fixed" /> : null}
                  </p>
                  <p className="text-xs text-muted-foreground">
                    {s.meeting.start_time} scheduled {s.eta ? `· ETA ${s.eta}` : ""} {s.leave_by ? `· leave by ${s.leave_by}` : ""} {s.travel_km != null ? `· ${s.travel_km} km / ${s.travel_min} min` : ""}
                  </p>
                  {s.conflict ? <p className="text-xs font-medium text-[var(--c-error)]">{s.conflict}</p> : null}
                </div>
                <PriorityChip priority={s.meeting.priority} label={s.meeting.priority_label} />
                <StatusChip status={s.meeting.status} label={s.meeting.status_label} />
                {p.can_approve && !s.done ? (
                  <div className="flex gap-0.5">
                    <Button variant="ghost" size="icon" className="h-8 w-8" disabled={i === 0 || !!busy} onClick={() => reorder(i, -1)} aria-label="Move up" data-testid={`plan-stop-up-${s.meeting.id}`}><ArrowUp className="h-4 w-4" /></Button>
                    <Button variant="ghost" size="icon" className="h-8 w-8" disabled={i === p.stops.length - 1 || !!busy} onClick={() => reorder(i, 1)} aria-label="Move down" data-testid={`plan-stop-down-${s.meeting.id}`}><ArrowDown className="h-4 w-4" /></Button>
                  </div>
                ) : null}
              </li>
            ))}
          </ol>
        )}
      </Card>

      {(p.needs_rescheduling || []).length ? (
        <Card title="Needs rescheduling" testId="plan-needs-rescheduling">
          {p.needs_rescheduling.map((n) => <p key={n.meeting_id} className="text-sm">{n.customer_name} · {n.start_time} (from {n.from_date})</p>)}
        </Card>
      ) : null}

      {p.approval_required && p.can_approve ? (
        <div className="flex flex-wrap items-center gap-2" data-testid="plan-approval-actions">
          <Button onClick={() => run("approve", () => api(`${base}/approve`, { method: "POST" }), "Plan approved")} disabled={!!busy} data-testid="plan-approve-button">
            <Check className="h-4 w-4" /> Approve plan
          </Button>
          <Button variant="outline" onClick={() => { setComment(""); setChanges(true); }} data-testid="plan-request-changes-button">
            <MessageSquareWarning className="h-4 w-4" /> Request changes
          </Button>
          <span className="text-xs text-muted-foreground">Reorder stops first to approve with changes.</span>
        </div>
      ) : null}

      <Modal open={changes} onOpenChange={setChanges} title="Request changes" testId="plan-changes-dialog"
        footer={<Button disabled={!comment.trim() || !!busy} onClick={async () => { if (await run("changes", () => api(`${base}/request-changes`, { method: "POST", body: { comment } }), "Changes requested")) setChanges(false); }} data-testid="plan-changes-submit-button">Send</Button>}>
        <Field label="Comment" htmlFor="plan-comment">
          <Textarea id="plan-comment" value={comment} onChange={(e) => setComment(e.target.value)} data-testid="plan-changes-comment-input" rows={4} />
        </Field>
      </Modal>
    </div>
  );
}

export default function Plans() {
  const today = useToday();
  const f = useFilters({});
  const queue = useApi("/plans/awaiting-approval");
  const emps = useEmployees();
  const team = useTeamFilter(useSupervisorScope(""));
  const employee = f.get("employee");
  const date = f.get("date") || addDays(today, 1);
  const queueItems = (queue.data?.items || []).filter((p) => !team || team(p.employee.id));
  const opts = (emps.data?.items || []).filter((u) => !team || team(u.id)).map((u) => [u.id, u.name]);

  return (
    <div data-testid="plans-page">
      <PageHeader title="Plans" subtitle="Approve, adjust and optimise daily route plans">
        <div className="flex flex-wrap items-center gap-2 rounded-xl border border-border bg-card p-2.5 shadow-sm">
          <Select id="plans-employee-select" data-testid="plans-employee-select" className="h-9 w-[200px]" value={employee} onChange={(v) => f.set({ employee: v })} placeholder="Choose an employee" options={opts} />
          <Segmented size="sm" value={date === today ? "today" : date === addDays(today, 1) ? "tomorrow" : "date"} onChange={(v) => v !== "date" && f.set({ date: v === "today" ? today : addDays(today, 1) })} testId="plans-day" options={[["today", "Today"], ["tomorrow", "Tomorrow"], ["date", "Date"]]} />
          <label htmlFor="plans-date" className="sr-only">Plan date</label>
          <DateInput id="plans-date" value={date} onCommit={(v) => f.set({ date: v })} data-testid="plans-date-input" />
          <FocusNotice />
        </div>
      </PageHeader>
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-[320px_1fr]">
        <Card title={`Awaiting approval (${queueItems.length})`} bodyClass="p-0" testId="plans-queue">
          {queue.isLoading ? <Loading rows={3} /> : !queueItems.length ? <Empty title="No plans waiting" hint="Submitted plans from your team appear here." /> : (
            <ul className="divide-y divide-border">
              {queueItems.map((p) => (
                <li key={p.id}>
                  <button onClick={() => f.set({ employee: p.employee.id, date: p.date })} className={`w-full px-5 py-3 text-left transition-colors hover:bg-muted/60 ${employee === p.employee.id && date === p.date ? "bg-accent" : ""}`} data-testid={`plans-queue-item-${p.id}`}>
                    <p className="text-sm font-semibold">{p.employee.name}</p>
                    <p className="text-xs text-muted-foreground">{dayLabel(p.date)} · {p.stops} stops</p>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </Card>
        {employee ? <PlanView key={`${employee}-${date}`} employee={employee} date={date} today={today} /> : <div className="fp-card"><Empty title="Pick a plan" hint="Choose one from the approvals queue or pick an employee and a day." /></div>}
      </div>
    </div>
  );
}
