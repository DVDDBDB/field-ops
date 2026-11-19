import { useState } from "react";
import { MeetingCard } from "@/components/schedule/MeetingCard";
import { fromMin, toMin } from "@/lib/fmt";
import { cn } from "@/lib/utils";

const START = 7 * 60;
const END = 21 * 60;
const SLOT = 30;
const W = 64; // px per 30 min

function lanes(items) {
  const sorted = [...items].sort((a, b) => toMin(a.start_time) - toMin(b.start_time));
  const ends = [];
  return sorted.map((m) => {
    const s = toMin(m.start_time);
    let lane = ends.findIndex((e) => e <= s);
    if (lane < 0) lane = ends.length;
    ends[lane] = s + (m.duration_min || 30);
    return { m, lane };
  });
}

/** Day view: rows = employees, columns = time. Drop position snaps to 15 minutes. */
export function CalendarDay({ rows, byRow, date, onDrop, selected, onToggle, onOpen }) {
  const [over, setOver] = useState(null);
  const slots = Array.from({ length: (END - START) / SLOT }, (_, i) => START + i * SLOT);
  const width = slots.length * W;
  return (
    <div className="overflow-auto rounded-xl border border-border bg-card" data-testid="schedule-day-view">
      <div style={{ width: width + 200 }}>
        <div className="sticky top-0 z-10 flex border-b border-border bg-muted/80 backdrop-blur">
          <div className="sticky left-0 z-10 w-[200px] shrink-0 bg-muted px-4 py-2 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">Employee</div>
          {slots.map((s) => (
            <div key={s} style={{ width: W }} className="shrink-0 border-l border-border py-2 pl-1.5 text-[11px] font-medium text-muted-foreground">
              {s % 60 === 0 ? fromMin(s) : ""}
            </div>
          ))}
        </div>
        {rows.map((r) => {
          const placed = lanes(byRow[r.id] || []);
          const h = Math.max(1, ...placed.map((p) => p.lane + 1)) * 52 + 8;
          return (
            <div key={r.id} className="flex border-b border-border last:border-0" data-testid={`schedule-row-${r.id}`}>
              <div className="sticky left-0 z-[5] flex w-[200px] shrink-0 flex-col justify-center border-r border-border bg-card px-4">
                <span className="truncate text-sm font-semibold">{r.name}</span>
                <span className="text-[11px] text-muted-foreground">{(byRow[r.id] || []).length} visits</span>
              </div>
              <div
                className={cn("relative transition-colors", over === r.id && "bg-accent/70")}
                style={{ width, height: h, backgroundImage: `repeating-linear-gradient(to right, hsl(var(--border)) 0 1px, transparent 1px ${W}px)` }}
                data-testid={`schedule-drop-${r.id}`}
                onDragOver={(e) => {
                  e.preventDefault();
                  setOver(r.id);
                }}
                onDragLeave={() => setOver(null)}
                onDrop={(e) => {
                  e.preventDefault();
                  setOver(null);
                  const id = e.dataTransfer.getData("text/meeting");
                  const rect = e.currentTarget.getBoundingClientRect();
                  const x = e.clientX - rect.left - (window.__fpGrabX || 0);
                  const mins = Math.min(END - 15, Math.max(START, START + Math.round(((x / W) * SLOT) / 15) * 15));
                  if (id) onDrop(id, { rowId: r.id, date, start_time: fromMin(mins) });
                }}
              >
                {placed.map(({ m, lane }) => (
                  <MeetingCard
                    key={m.id}
                    m={m}
                    compact
                    selected={selected.has(m.id)}
                    onToggle={onToggle}
                    onOpen={onOpen}
                    style={{
                      position: "absolute",
                      top: 4 + lane * 52,
                      height: 48,
                      left: Math.max(0, ((toMin(m.start_time) - START) / SLOT) * W),
                      width: Math.max(96, ((m.duration_min || 30) / SLOT) * W - 4),
                    }}
                  />
                ))}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
