import { useEffect, useState } from "react";
import { CheckCircle2, Eye } from "lucide-react";
import { api } from "@/lib/api";
import { useApi, useRun } from "@/lib/hooks";
import { Banner, Chip, ErrorBox, Field, Kv, Loading, Modal, Spinner } from "@/components/common";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";

export const ALERT_STATUS_TONE = { open: "warning", acknowledged: "info", resolved: "success" };
const LEVEL = { 1: "Supervisor(s)", 2: "Regional Manager / Admins" };

function Act({ title, a, testId }) {
  if (!a) return null;
  return (
    <div className="rounded-lg border border-border p-3 text-sm" data-testid={testId}>
      <p className="font-semibold">{title}</p>
      <p className="text-xs text-muted-foreground">{a.auto ? "Automatically" : a.by?.name || "—"}{a.time ? ` · ${a.time}` : ""}</p>
      {a.note ? <p className="mt-1">{a.note}</p> : null}
    </div>
  );
}

// REQ-296…303: alert detail with acknowledge/resolve (with note) and escalation history.
export function AlertDialog({ id, onClose }) {
  const q = useApi(id ? `/alerts/${id}` : null);
  const { busy, run } = useRun();
  const [note, setNote] = useState("");
  useEffect(() => setNote(""), [id]);
  const a = q.data;
  const act = (kind) => run(kind, () => api(`/alerts/${id}/${kind}`, { method: "POST", body: { note } }), kind === "acknowledge" ? "Alert acknowledged" : "Alert resolved").then(() => setNote("")).catch(() => null);

  return (
    <Modal open={!!id} onOpenChange={(o) => !o && onClose()} title={a?.label || "Alert"} description={a ? `${a.user?.name} · ${a.date} ${a.time}` : undefined} testId="alert-dialog" className="sm:max-w-xl">
      {q.isLoading ? <Loading rows={3} /> : q.error ? <ErrorBox error={q.error} /> : a ? (
        <div className="space-y-5">
          <div className="flex flex-wrap gap-2">
            <Chip tone={ALERT_STATUS_TONE[a.status] || "neutral"} className="capitalize" data-testid="alert-status">{a.status}</Chip>
            <Chip tone={a.severity === "high" ? "error" : a.severity === "medium" ? "warning" : "info"} plain className="capitalize">{a.severity}</Chip>
            {a.escalation_level ? <Chip tone="error" plain data-testid="alert-escalation-level">Escalation level {a.escalation_level}</Chip> : null}
          </div>
          <section data-testid="alert-escalation-history">
            <h3 className="mb-2 text-[11px] font-bold uppercase tracking-wider text-muted-foreground">Escalation history</h3>
            {!a.escalations?.length ? <p className="text-sm text-muted-foreground">Not escalated</p> : (
              <ol className="relative space-y-3 border-l border-border pl-5">
                {a.escalations.map((e) => (
                  <li key={e.level} className="relative" data-testid={`alert-escalation-${e.level}`}>
                    <span className="absolute -left-[25px] top-1 h-2.5 w-2.5 rounded-full border-2 border-card bg-[var(--c-error)]" />
                    <p className="text-sm font-semibold">Level {e.level} · {LEVEL[e.level] || "Escalated"}</p>
                    <p className="text-xs text-muted-foreground">{e.date} {e.time} · to {(e.to || []).map((t) => t.name).join(", ") || "—"}</p>
                  </li>
                ))}
              </ol>
            )}
          </section>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            <Act title="Acknowledged" a={a.acknowledged} testId="alert-acknowledged" />
            <Act title="Resolved" a={a.resolution} testId="alert-resolution" />
          </div>
          {a.status !== "resolved" ? (
            <div className="space-y-3">
              <Field label="Note" htmlFor="alert-note">
                <Textarea id="alert-note" rows={3} value={note} onChange={(e) => setNote(e.target.value)} placeholder="What was done or agreed" data-testid="alert-note-input" />
              </Field>
              <div className="flex justify-end gap-2">
                {a.status === "open" ? <Button variant="outline" disabled={!!busy} onClick={() => act("acknowledge")} data-testid="alert-acknowledge-button">{busy === "acknowledge" ? <Spinner /> : <Eye className="h-4 w-4" />} Acknowledge</Button> : null}
                <Button disabled={!!busy} onClick={() => act("resolve")} data-testid="alert-resolve-button">{busy === "resolve" ? <Spinner /> : <CheckCircle2 className="h-4 w-4" />} Resolve</Button>
              </div>
            </div>
          ) : <Banner tone="success">This alert is resolved and no longer escalates.</Banner>}
          {!a.is_alert ? null : <Kv label="Linked to">{a.ref ? `${a.ref.type.replace("_", " ")}` : "—"}</Kv>}
        </div>
      ) : null}
    </Modal>
  );
}
