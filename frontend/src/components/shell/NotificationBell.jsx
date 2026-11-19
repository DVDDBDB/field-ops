import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Bell, CheckCheck } from "lucide-react";
import { toast } from "sonner";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { api } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { queryClient } from "@/lib/query";
import { useSocket } from "@/lib/realtime";
import { Empty } from "@/components/common";
import { cn } from "@/lib/utils";

const PATH = "/notifications";

// REQ-241: Phase 5 in-app notifications on the web (REST + WebSocket push).
export function NotificationBell() {
  const [open, setOpen] = useState(false);
  const navigate = useNavigate();
  const q = useApi(PATH, { refetchInterval: 30000 });
  const unread = q.data?.unread ?? 0;

  useSocket((m) => {
    if (m.type !== "notification" || !m.notification) return;
    queryClient.setQueryData([PATH], (old) => {
      const items = [m.notification, ...((old?.items || []).filter((x) => x.id !== m.notification.id))];
      return { items, unread: m.unread ?? (old?.unread || 0) + 1 };
    });
    toast(m.notification.title, { description: m.notification.body });
  });

  const openItem = async (n) => {
    setOpen(false);
    if (!n.read) {
      await api(`/notifications/${n.id}/read`, { method: "POST" }).catch(() => null);
      queryClient.invalidateQueries({ queryKey: [PATH] });
    }
    const l = n.link;
    if (!l) return;
    if (l.type === "meeting") navigate(`/visits?visit=${l.id}`);
    else if (l.type === "plan") navigate(`/plans?employee=${l.id}${l.date ? `&date=${l.date}` : ""}`);
    else if (l.type === "alert") navigate(`/exceptions?alert=${l.id}`);
    else if (l.type === "summary") navigate(`/summaries?id=${l.id}`);
    else if (l.type === "customer") navigate(`/customers/${l.id}`);
    else navigate("/follow-ups?view=list");
  };

  const readAll = async () => {
    await api("/notifications/read-all", { method: "POST" }).catch(() => null);
    queryClient.invalidateQueries({ queryKey: [PATH] });
  };

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger
        data-testid="notification-bell"
        aria-label={`Notifications, ${unread} unread`}
        className="relative flex h-9 w-9 items-center justify-center rounded-lg border border-border bg-card text-muted-foreground shadow-sm transition-colors hover:text-foreground"
      >
        <Bell className="h-4 w-4" />
        {unread ? (
          <span data-testid="notification-unread-count" className="absolute -right-1.5 -top-1.5 min-w-[18px] rounded-full bg-[var(--c-error)] px-1 text-center text-[10px] font-bold leading-[18px] text-white">
            {unread > 99 ? "99+" : unread}
          </span>
        ) : null}
      </PopoverTrigger>
      <PopoverContent align="end" className="w-[380px] p-0">
        <div className="flex items-center justify-between border-b border-border px-4 py-3">
          <p className="text-sm font-semibold">Notifications</p>
          <button onClick={readAll} disabled={!unread} className="flex items-center gap-1 text-xs font-semibold text-primary disabled:opacity-40" data-testid="notifications-read-all-button">
            <CheckCheck className="h-3.5 w-3.5" /> Mark all read
          </button>
        </div>
        <div className="max-h-[420px] overflow-y-auto" data-testid="notifications-list">
          {(q.data?.items || []).length === 0 ? (
            <Empty title="You're all caught up" hint="Schedule changes, urgent assignments and follow-up reminders appear here." icon={Bell} />
          ) : (
            q.data.items.map((n) => (
              <button
                key={n.id}
                onClick={() => openItem(n)}
                data-testid={`notification-item-${n.id}`}
                className={cn("flex w-full gap-3 border-b border-border px-4 py-3 text-left transition-colors last:border-0 hover:bg-muted/60", !n.read && "bg-accent/60")}
              >
                <span className={cn("mt-1.5 h-2 w-2 shrink-0 rounded-full", n.read ? "bg-transparent" : "bg-[var(--c-info)]")} />
                <span className="min-w-0 flex-1">
                  <span className="block text-sm font-semibold">{n.title}</span>
                  <span className="mt-0.5 block text-xs text-muted-foreground">{n.body}</span>
                  <span className="mt-1 block text-[11px] text-muted-foreground">
                    {n.date} · {n.time}
                  </span>
                </span>
              </button>
            ))
          )}
        </div>
      </PopoverContent>
    </Popover>
  );
}
