import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowUp, Check, History, MessageSquarePlus, Sparkles, Trash2 } from "lucide-react";
import { api } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { useSession } from "@/lib/auth";
import { queryClient } from "@/lib/query";
import { Banner, Spinner } from "@/components/common";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { cn } from "@/lib/utils";

export function aiLink(l, card = false) {
  if (!l) return null;
  if (card && l.type === "employee") return `/live?focus=${l.id}`;
  const [a, b] = String(l.id || "").split(":");
  return {
    employee: `/people/${l.id}`, meeting: `/visits?visit=${l.id}`, visits: `/visits?range=custom&from=${l.id}&to=${l.id}&tab=completed`,
    customer: `/customers/${l.id}`, plan: `/plans?employee=${a}${b ? `&date=${b}` : ""}`, follow_up: "/follow-ups?view=list",
    alert: `/exceptions?alert=${l.id}`, leave: "/approvals?tab=leave", expense: `/expenses?id=${l.id}`,
  }[l.type] || null;
}

function DataCard({ c, i }) {
  const to = aiLink(c.link, true);
  return (
    <div className="mt-2 overflow-hidden rounded-xl border border-border bg-card" data-testid={`ask-ai-card-${i}`}>
      <div className="flex items-center justify-between gap-2 border-b border-border px-3 py-2">
        <p className="text-xs font-semibold">{c.title}</p>
        {to ? <Link to={to} className="text-[11px] font-semibold text-primary hover:underline" data-testid={`ask-ai-card-link-${i}`}>Open →</Link> : null}
      </div>
      {c.type === "employee" ? <p className="px-3 py-2 text-xs text-muted-foreground">{c.subtitle}</p> : null}
      {c.type === "list" ? (
        <ul className="divide-y divide-border">
          {(c.items || []).map((it, j) => {
            const l = aiLink(it.link);
            const body = <><span className="block text-xs font-medium">{it.title}</span><span className="block text-[11px] text-muted-foreground">{it.subtitle}</span></>;
            return <li key={j} className="px-3 py-1.5">{l ? <Link to={l} className="block hover:underline">{body}</Link> : body}</li>;
          })}
        </ul>
      ) : null}
      {c.type === "table" ? (
        <table className="w-full text-xs">
          <thead><tr>{(c.columns || []).map((h) => <th key={h} className="bg-muted/60 px-3 py-1.5 text-left font-semibold">{h}</th>)}</tr></thead>
          <tbody className="divide-y divide-border">{(c.rows || []).map((r, j) => <tr key={j}>{r.map((v, k) => <td key={k} className="px-3 py-1.5">{String(v)}</td>)}</tr>)}</tbody>
        </table>
      ) : null}
    </div>
  );
}

function ActionCard({ a, onUpdate }) {
  const [busy, setBusy] = useState(null);
  const [error, setError] = useState(null);
  const go = async (kind) => {
    setBusy(kind);
    setError(null);
    try {
      onUpdate(await api(`/ask-ai/actions/${a.id}/${kind}`, { method: "POST" }));
      queryClient.invalidateQueries();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(null);
    }
  };
  return (
    <div className="mt-2 rounded-xl border border-ring/40 bg-accent/60 p-3" data-testid={`ask-ai-action-${a.id}`}>
      <p className="text-sm font-medium">{a.text}</p>
      {a.status === "pending" ? (
        <div className="mt-2 flex gap-2">
          <Button size="sm" onClick={() => go("confirm")} disabled={!!busy} data-testid={`ask-ai-action-confirm-${a.id}`}>{busy === "confirm" ? <Spinner /> : <Check className="h-3.5 w-3.5" />} Confirm</Button>
          <Button size="sm" variant="outline" onClick={() => go("cancel")} disabled={!!busy} data-testid={`ask-ai-action-cancel-${a.id}`}>Cancel</Button>
        </div>
      ) : (
        <p data-testid={`ask-ai-action-status-${a.id}`} className={cn("mt-2 text-xs font-semibold", a.status === "done" ? "text-[var(--c-success)]" : a.status === "failed" ? "text-[var(--c-error)]" : "text-muted-foreground")}>
          {a.status === "done" ? `Done${a.result ? ` — ${typeof a.result === "string" ? a.result : a.result.message || ""}` : ""}` : a.status === "cancelled" ? "Cancelled" : a.status === "failed" ? `Failed${a.result ? ` — ${a.result.message || a.result}` : ""}` : a.status}
        </p>
      )}
      {error ? <p className="mt-2 text-xs font-medium text-[var(--c-error)]" data-testid={`ask-ai-action-error-${a.id}`}>{error}</p> : null}
    </div>
  );
}

function Message({ m, onAction }) {
  const me = m.role === "user";
  return (
    <div className={cn("flex", me ? "justify-end" : "justify-start")} data-testid={`ask-ai-msg-${m.role}`}>
      <div className={cn("max-w-[88%] rounded-2xl px-3.5 py-2.5 text-sm", me ? "bg-primary text-primary-foreground" : "bg-muted")}>
        <p className="whitespace-pre-wrap leading-relaxed">{m.text}</p>
        {(m.cards || []).map((c, i) => <DataCard key={i} c={c} i={`${m.id}-${i}`} />)}
        {(m.actions || []).map((a) => <ActionCard key={a.id} a={a} onUpdate={(n) => onAction(m.id, n)} />)}
      </div>
    </div>
  );
}

// REQ-328…342: floating Ask AI with conversation history, cards with deep links, confirmable actions.
export function AskAI() {
  const s = useSession();
  const status = useApi("/ask-ai/status");
  const [open, setOpen] = useState(false);
  const [showHistory, setShowHistory] = useState(false);
  const [cid, setCid] = useState(null);
  const [msgs, setMsgs] = useState([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState(null);
  const convs = useApi(open ? "/ask-ai/conversations" : null);
  const end = useRef(null);
  useEffect(() => {
    end.current?.scrollIntoView({ behavior: "smooth" });
  }, [msgs, busy]);
  if (s.company?.ai_features?.ask_ai === false || status.data?.enabled === false) return null;

  const load = async (id) => {
    const d = await api(`/ask-ai/conversations/${id}`).catch(() => null);
    if (d) { setCid(id); setMsgs(d.messages); setShowHistory(false); setNotice(null); }
  };
  const send = async () => {
    const q = text.trim();
    if (!q || busy) return;
    setText("");
    setNotice(null);
    setMsgs((m) => [...m, { id: `tmp-${Date.now()}`, role: "user", text: q }]);
    setBusy(true);
    try {
      const r = await api("/ask-ai/messages", { method: "POST", body: { text: q, conversation_id: cid } });
      if (r.rate_limited || r.unavailable) setNotice(r.message);
      else {
        setCid(r.conversation_id);
        setMsgs((m) => [...m.slice(0, -1), r.question, r.answer]);
        queryClient.invalidateQueries({ queryKey: ["/ask-ai/conversations"] });
      }
    } catch (e) {
      setNotice(e.message);
    } finally {
      setBusy(false);
    }
  };
  const onAction = (mid, a) => setMsgs((ms) => ms.map((m) => (m.id === mid ? { ...m, actions: m.actions.map((x) => (x.id === a.id ? a : x)) } : m)));

  return (
    <>
      <button onClick={() => setOpen(true)} data-testid="ask-ai-button" aria-label="Ask AI"
        className="fixed bottom-6 right-6 z-40 flex h-12 items-center gap-2 rounded-full bg-primary px-5 text-sm font-semibold text-primary-foreground shadow-xl transition-all hover:-translate-y-0.5 hover:shadow-2xl">
        <Sparkles className="h-4 w-4" /> Ask AI
      </button>
      <Sheet open={open} onOpenChange={setOpen}>
        <SheetContent side="right" className="flex w-full flex-col gap-0 p-0 sm:max-w-[480px]" data-testid="ask-ai-panel">
          <SheetHeader className="border-b border-border px-5 py-4 text-left">
            <SheetTitle className="flex items-center gap-2"><Sparkles className="h-4 w-4 text-primary" /> Ask AI</SheetTitle>
            <SheetDescription>{"Answers use only data you're allowed to see. Changes always ask you to confirm."}</SheetDescription>
            <div className="flex gap-2 pt-1">
              <Button size="sm" variant="outline" onClick={() => { setCid(null); setMsgs([]); setNotice(null); setShowHistory(false); }} data-testid="ask-ai-new-button"><MessageSquarePlus className="h-3.5 w-3.5" /> New chat</Button>
              <Button size="sm" variant={showHistory ? "secondary" : "ghost"} onClick={() => setShowHistory((v) => !v)} data-testid="ask-ai-history-button"><History className="h-3.5 w-3.5" /> History</Button>
            </div>
          </SheetHeader>
          {showHistory ? (
            <ul className="flex-1 divide-y divide-border overflow-y-auto" data-testid="ask-ai-history">
              {(convs.data?.items || []).length === 0 ? <p className="p-5 text-sm text-muted-foreground">No conversations yet</p> : null}
              {(convs.data?.items || []).map((c) => (
                <li key={c.id} className="group flex items-center gap-2 px-5 py-3 hover:bg-muted/60">
                  <button className="min-w-0 flex-1 text-left" onClick={() => load(c.id)} data-testid={`ask-ai-conversation-${c.id}`}>
                    <p className="truncate text-sm font-medium">{c.title}</p>
                    <p className="text-[11px] text-muted-foreground">{c.updated_at ? new Date(c.updated_at).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : ""}</p>
                  </button>
                  <button aria-label="Delete conversation" className="rounded p-1 text-muted-foreground opacity-0 hover:text-[var(--c-error)] group-hover:opacity-100" data-testid={`ask-ai-delete-${c.id}`}
                    onClick={async () => { await api(`/ask-ai/conversations/${c.id}`, { method: "DELETE" }).catch(() => null); if (cid === c.id) { setCid(null); setMsgs([]); } convs.refetch(); }}>
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </li>
              ))}
            </ul>
          ) : (
            <div className="flex-1 space-y-3 overflow-y-auto px-5 py-4" data-testid="ask-ai-messages" onClick={(e) => { if (e.target.closest("a")) setOpen(false); }}>
              {!msgs.length ? (
                <div className="space-y-2 pt-6 text-center">
                  <p className="text-sm font-semibold">What do you want to know?</p>
                  {["Which employees have not completed their visits?", "Summarize this week's pending follow-ups.", "Which employee travelled the most but completed the fewest visits?"].map((q) => (
                    <button key={q} onClick={() => setText(q)} className="mx-1 rounded-full border border-border px-3 py-1 text-xs hover:bg-muted" data-testid="ask-ai-suggestion">{q}</button>
                  ))}
                </div>
              ) : null}
              {msgs.map((m) => <Message key={m.id} m={m} onAction={onAction} />)}
              {busy ? <div className="flex items-center gap-2 text-sm text-muted-foreground" data-testid="ask-ai-loading"><Spinner /> Thinking — this can take a few seconds…</div> : null}
              {notice ? <Banner tone="warning" testId="ask-ai-notice">{notice}</Banner> : null}
              <div ref={end} />
            </div>
          )}
          <form className="flex items-end gap-2 border-t border-border p-3" onSubmit={(e) => { e.preventDefault(); send(); }}>
            <label htmlFor="ask-ai-input" className="sr-only">Ask a question</label>
            <Textarea id="ask-ai-input" rows={2} value={text} onChange={(e) => setText(e.target.value)} placeholder="Ask about your team, visits, follow-ups…" className="min-h-[44px] resize-none"
              onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); } }} data-testid="ask-ai-input" />
            <Button type="submit" size="icon" disabled={!text.trim() || busy} aria-label="Send" data-testid="ask-ai-send-button"><ArrowUp className="h-4 w-4" /></Button>
          </form>
        </SheetContent>
      </Sheet>
    </>
  );
}
