import { useEffect, useState } from "react";
import { CalendarDays, MessageCircle } from "lucide-react";
import { api } from "@/lib/api";
import { useApi, useRun } from "@/lib/hooks";
import { Banner, Chip, Field, Loading, Modal, Spinner } from "@/components/common";
import { Button } from "@/components/ui/button";
import { Switch } from "@/components/ui/switch";

export const WA_NOT_CONNECTED = "WhatsApp not connected — add your WhatsApp Business details in Settings";
const GC_NOT_SETUP = "Google Calendar isn't set up yet — ask your admin";

function WhatsAppCard({ open }) {
  const q = useApi(open ? "/me/whatsapp" : null);
  const { busy, run } = useRun();
  const [phone, setPhone] = useState("");
  useEffect(() => { if (q.data?.phone) setPhone(q.data.phone); }, [q.data?.phone]);
  const w = q.data;
  const setOptIn = (v) => run("wa", () => api("/me/whatsapp", { method: "PUT", body: { phone, opt_in: v } }), v ? "WhatsApp messages turned on" : "WhatsApp messages turned off").catch(() => null);
  return (
    <section className="space-y-3 rounded-xl border border-border p-4" data-testid="whatsapp-card">
      <p className="flex items-center gap-2 text-sm font-semibold"><MessageCircle className="h-4 w-4 text-muted-foreground" /> WhatsApp</p>
      {!w ? <Loading rows={2} /> : (
        <>
          {!w.available ? <Banner tone="warning" testId="whatsapp-unavailable">{WA_NOT_CONNECTED}</Banner> : null}
          <Field label="WhatsApp number (+91)" htmlFor="wa-me-phone">
            <input id="wa-me-phone" className="fp-input" value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="+91 98XXXXXXXX" data-testid="whatsapp-phone-input" />
          </Field>
          <label htmlFor="wa-optin" className="flex items-center justify-between gap-4 text-sm">
            I agree to receive FieldPilot messages on WhatsApp
            <Switch id="wa-optin" checked={!!w.opt_in} disabled={busy === "wa" || !phone.trim()} onCheckedChange={setOptIn} data-testid="whatsapp-optin-switch" />
          </label>
          <p className="text-xs text-muted-foreground">Choose which categories use WhatsApp in Notification preferences.</p>
        </>
      )}
    </section>
  );
}

function CalendarCard({ open }) {
  const q = useApi(open ? "/me/google-calendar" : null);
  const { busy, run } = useRun();
  const g = q.data;
  const connect = () => run("gc", () => api("/me/google-calendar/connect", { method: "POST" })).then((r) => r?.auth_url && window.open(r.auth_url, "_blank", "noopener")).catch(() => null);
  return (
    <section className="space-y-3 rounded-xl border border-border p-4" data-testid="gcal-card">
      <p className="flex items-center gap-2 text-sm font-semibold"><CalendarDays className="h-4 w-4 text-muted-foreground" /> Google Calendar</p>
      {!g ? <Loading rows={2} /> : !g.configured ? (
        <p className="text-sm text-muted-foreground" data-testid="gcal-not-configured">{GC_NOT_SETUP}</p>
      ) : (
        <>
          <p className="text-sm text-muted-foreground">Your FieldPilot meetings are copied to your Google Calendar (one-way). Changes appear within a minute.</p>
          {g.message ? <Banner tone="warning" testId="gcal-reconnect-message">{g.message}</Banner> : null}
          {g.connected ? (
            <div className="flex flex-wrap items-center gap-3">
              <Chip tone="success" data-testid="gcal-connected">Connected{g.email ? ` · ${g.email}` : ""}</Chip>
              {g.last_sync ? <span className="text-xs text-muted-foreground">Last sync {new Date(g.last_sync).toLocaleString("en-IN")}</span> : null}
              <Button size="sm" variant="destructive" className="ml-auto" disabled={!!busy} onClick={() => run("gc", () => api("/me/google-calendar/disconnect", { method: "POST" }), "Google Calendar disconnected").catch(() => null)} data-testid="gcal-disconnect-button">Disconnect</Button>
            </div>
          ) : (
            <Button onClick={connect} disabled={!!busy} data-testid="gcal-connect-button">{busy ? <Spinner /> : <CalendarDays className="h-4 w-4" />} {g.status === "expired" ? "Reconnect Google Calendar" : "Connect Google Calendar"}</Button>
          )}
        </>
      )}
    </section>
  );
}

/** Per-user WhatsApp opt-in (REQ-382) and Google Calendar connect (REQ-383…387). */
export function ConnectionsDialog({ open, onOpenChange }) {
  return (
    <Modal open={open} onOpenChange={onOpenChange} title="Connections" description="WhatsApp and Google Calendar" testId="connections-dialog" className="sm:max-w-lg">
      <WhatsAppCard open={open} />
      <CalendarCard open={open} />
    </Modal>
  );
}
