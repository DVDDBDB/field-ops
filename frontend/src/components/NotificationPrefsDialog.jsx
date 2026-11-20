import { api } from "@/lib/api";
import { useApi, useRun } from "@/lib/hooks";
import { Banner, ErrorBox, Loading, Modal } from "@/components/common";
import { WA_NOT_CONNECTED } from "@/components/ConnectionsDialog";
import { Switch } from "@/components/ui/switch";

// REQ-284/285: category × channel; in-app is always on. REQ-378/380: WhatsApp only once the company has connected it.
export function NotificationPrefsDialog({ open, onOpenChange }) {
  const q = useApi(open ? "/me/notification-prefs" : null);
  const wa = useApi(open ? "/me/whatsapp" : null);
  const { busy, run } = useRun();
  const waOn = !!wa.data?.available;
  const channels = waOn ? ["push", "email", "whatsapp"] : ["push", "email"];
  const toggle = (key, ch, v) => run(`${key}-${ch}`, () => api("/me/notification-prefs", { method: "PUT", body: { categories: { [key]: { [ch]: v } } } }), "Preferences saved").catch(() => null);
  return (
    <Modal open={open} onOpenChange={onOpenChange} title="Notification preferences" description="Choose how each kind of notification reaches you." testId="notification-prefs-dialog" className="sm:max-w-xl">
      {q.isLoading ? <Loading rows={5} /> : <ErrorBox error={q.error} />}
      {q.data ? (
        <>
          <div className="overflow-hidden rounded-xl border border-border">
            <table className="w-full">
              <thead>
                <tr>{["Category", "In-app", "Push", "Email", ...(waOn ? ["WhatsApp"] : [])].map((h) => <th key={h} className="fp-th">{h}</th>)}</tr>
              </thead>
              <tbody className="divide-y divide-border">
                {q.data.categories.map((c) => (
                  <tr key={c.key} data-testid={`notification-pref-row-${c.key}`}>
                    <td className="fp-td font-semibold">{c.label}</td>
                    <td className="fp-td text-xs font-semibold text-muted-foreground">Always on</td>
                    {channels.map((ch) => (
                      <td key={ch} className="fp-td">
                        {ch === "whatsapp" && !c.whatsapp_available ? <span className="text-muted-foreground">—</span> : (
                          <Switch checked={!!c[ch]} disabled={busy === `${c.key}-${ch}` || (ch === "whatsapp" && !c[ch] && !wa.data?.opt_in)} onCheckedChange={(v) => toggle(c.key, ch, v)} aria-label={`${c.label} ${ch}`} data-testid={`notification-pref-${c.key}-${ch}`} />
                        )}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {wa.data && !waOn ? <Banner tone="info" testId="notification-prefs-whatsapp-off">{WA_NOT_CONNECTED}</Banner> : null}
          {waOn && !wa.data?.opt_in ? <p className="text-xs text-muted-foreground" data-testid="notification-prefs-whatsapp-optin-hint">Turn on WhatsApp messages in Connections first.</p> : null}
          <p className="text-sm text-muted-foreground" data-testid="notification-prefs-note">{q.data.note || "In-app notifications are always kept so nothing is lost."}</p>
        </>
      ) : null}
    </Modal>
  );
}
