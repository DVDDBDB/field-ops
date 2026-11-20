import { Lock, Plane } from "lucide-react";
import { Checkbox } from "@/components/ui/checkbox";
import { PRIORITY_TONE, STATUS_TONE } from "@/lib/fmt";
import { cn } from "@/lib/utils";

/** Draggable schedule card. Only planned visits can be moved (backend rule). */
export function MeetingCard({ m, selected, onToggle, onOpen, compact = false, style }) {
  const draggable = m.status === "planned";
  return (
    <div
      draggable={draggable}
      onDragStart={(e) => {
        e.dataTransfer.setData("text/meeting", m.id);
        e.dataTransfer.effectAllowed = "move";
        const r = e.currentTarget.getBoundingClientRect();
        window.__fpGrabX = e.clientX - r.left;
      }}
      onClick={() => onOpen(m)}
      onKeyDown={(e) => (e.key === "Enter" ? onOpen(m) : null)}
      tabIndex={0}
      role="button"
      style={style}
      data-testid={`schedule-card-${m.id}`}
      data-timing={m.timing}
      className={cn(
        "group relative flex items-start gap-1.5 overflow-hidden rounded-md border border-l-[3px] bg-card px-2 py-1.5 text-left shadow-sm transition-all hover:shadow-md",
        `bar-${PRIORITY_TONE[m.priority]}`,
        draggable ? "cursor-grab active:cursor-grabbing" : "opacity-75",
        selected && "ring-2 ring-ring",
      )}
      title={`${m.start_time}–${m.end_time} ${m.customer?.name} · ${m.priority_label} · ${m.status_label}${m.timing === "fixed" ? " · Fixed" : ""}${m.leave_flag ? ` · ${m.leave_flag}` : ""}`}
    >
      <span onClick={(e) => e.stopPropagation()} className={cn("pt-0.5", !selected && "opacity-0 group-hover:opacity-100 focus-within:opacity-100")}>
        <Checkbox checked={selected} onCheckedChange={() => onToggle(m.id)} aria-label={`Select ${m.customer?.name}`} data-testid={`schedule-select-${m.id}`} className="h-3.5 w-3.5" />
      </span>
      <span className="min-w-0 flex-1">
        <span className="flex items-center gap-1 text-[11px] font-bold tabular-nums">
          {m.start_time}
          {m.timing === "fixed" ? <Lock className="h-3 w-3 text-[var(--c-warning)]" aria-label="Fixed" /> : null}
          {m.leave_flag ? <Plane className="h-3 w-3 text-[var(--c-error)]" aria-label={m.leave_flag} data-testid={`schedule-leave-flag-${m.id}`} /> : null}
          <span className={cn("ml-auto h-1.5 w-1.5 shrink-0 rounded-full", `tone-${STATUS_TONE[m.status]}`)} style={{ background: "currentColor" }} />
        </span>
        <span className={cn("block truncate text-xs font-semibold", compact && "text-[11px]")}>{m.customer?.name}</span>
        {!compact ? <span className="block truncate text-[11px] text-muted-foreground">{m.status_label}</span> : null}
      </span>
    </div>
  );
}
