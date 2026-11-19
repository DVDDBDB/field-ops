import { useState } from "react";
import { MeetingCard } from "@/components/schedule/MeetingCard";
import { addDays, dayLabel, toMin } from "@/lib/fmt";
import { cn } from "@/lib/utils";

/** Week view: rows = employees, columns = days. Dropping keeps the start time and changes day/employee. */
export function CalendarWeek({ rows, byRowDay, start, today, onDrop, selected, onToggle, onOpen }) {
  const [over, setOver] = useState(null);
  const days = Array.from({ length: 7 }, (_, i) => addDays(start, i));
  return (
    <div className="overflow-auto rounded-xl border border-border bg-card" data-testid="schedule-week-view">
      <div className="grid min-w-[1180px]" style={{ gridTemplateColumns: "200px repeat(7, minmax(140px, 1fr))" }}>
        <div className="sticky top-0 z-10 border-b border-border bg-muted px-4 py-2 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">Employee</div>
        {days.map((d) => (
          <div key={d} className={cn("sticky top-0 z-10 border-b border-l border-border bg-muted px-3 py-2 text-xs font-semibold", d === today && "text-primary")}>
            {dayLabel(d)}
          </div>
        ))}
        {rows.map((r) => (
          <Row key={r.id} r={r} days={days} byRowDay={byRowDay} over={over} setOver={setOver} onDrop={onDrop} selected={selected} onToggle={onToggle} onOpen={onOpen} />
        ))}
      </div>
    </div>
  );
}

function Row({ r, days, byRowDay, over, setOver, onDrop, selected, onToggle, onOpen }) {
  return (
    <>
      <div className="sticky left-0 z-[5] flex flex-col justify-center border-b border-border bg-card px-4 py-2" data-testid={`schedule-row-${r.id}`}>
        <span className="truncate text-sm font-semibold">{r.name}</span>
      </div>
      {days.map((d) => {
        const key = `${r.id}|${d}`;
        const list = [...(byRowDay[key] || [])].sort((a, b) => toMin(a.start_time) - toMin(b.start_time));
        return (
          <div
            key={d}
            data-testid={`schedule-cell-${r.id}-${d}`}
            className={cn("min-h-[72px] space-y-1 border-b border-l border-border p-1.5 transition-colors", over === key && "bg-accent/70")}
            onDragOver={(e) => {
              e.preventDefault();
              setOver(key);
            }}
            onDragLeave={() => setOver(null)}
            onDrop={(e) => {
              e.preventDefault();
              setOver(null);
              const id = e.dataTransfer.getData("text/meeting");
              if (id) onDrop(id, { rowId: r.id, date: d });
            }}
          >
            {list.map((m) => (
              <MeetingCard key={m.id} m={m} compact selected={selected.has(m.id)} onToggle={onToggle} onOpen={onOpen} />
            ))}
          </div>
        );
      })}
    </>
  );
}
