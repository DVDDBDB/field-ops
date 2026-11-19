import { useEffect, useMemo, useState } from "react";
import { Pause, Play, RotateCcw } from "lucide-react";
import { useApi, useToday } from "@/lib/hooks";
import { MapCanvas } from "@/lib/maps";
import { HEX } from "@/lib/fmt";
import { Chip, Empty, ErrorBox, Kv, Loading, Modal, Segmented } from "@/components/common";
import { Button } from "@/components/ui/button";
import { DateInput } from "@/components/DateInput";

// REQ-247: date-wise route history with 1×/4×/16× playback over the points the backend returned.
export function RouteHistoryDialog({ user, open, onOpenChange, initialDate }) {
  const today = useToday();
  const [date, setDate] = useState(initialDate || today);
  const [idx, setIdx] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState("1");
  const q = useApi(open && user ? `/tracking/users/${user.id}/route?date=${date}` : null);
  const pts = useMemo(() => q.data?.points || [], [q.data]);

  useEffect(() => {
    setIdx(0);
    setPlaying(false);
  }, [date, user?.id]);
  useEffect(() => {
    if (open) setDate(initialDate || today);
  }, [open, initialDate, today]);

  useEffect(() => {
    if (!playing || !pts.length) return;
    const t = setInterval(() => {
      setIdx((i) => {
        if (i >= pts.length - 1) {
          setPlaying(false);
          return i;
        }
        return i + 1;
      });
    }, 1000 / Number(speed));
    return () => clearInterval(t);
  }, [playing, speed, pts.length]);

  const cur = pts[idx];
  const lines = useMemo(() => [{ id: "route", path: pts.map((p) => ({ lat: p.lat, lng: p.lng })), color: HEX.info }], [pts]);
  const markers = useMemo(() => (cur ? [{ id: "cur", lat: cur.lat, lng: cur.lng, color: HEX.success, title: cur.time }] : []), [cur]);
  const s = q.data?.summary;

  return (
    <Modal open={open} onOpenChange={onOpenChange} title={`Route history — ${user?.name || ""}`} className="sm:max-w-5xl" testId="route-history-dialog">
      <div className="flex flex-wrap items-center gap-3">
        <label htmlFor="route-date" className="text-sm font-semibold">
          Date
        </label>
        <DateInput id="route-date" max={today} value={date} onCommit={(v) => setDate(v || today)} className="fp-input h-9 w-[170px]" data-testid="route-history-date-input" />
        <div className="ml-auto flex items-center gap-2">
          <Button size="sm" variant="outline" onClick={() => setPlaying((p) => !p)} disabled={!pts.length} data-testid="route-playback-toggle">
            {playing ? <Pause className="h-4 w-4" /> : <Play className="h-4 w-4" />}
            {playing ? "Pause" : "Play"}
          </Button>
          <Button size="sm" variant="ghost" onClick={() => setIdx(0)} disabled={!pts.length} aria-label="Restart" data-testid="route-playback-restart">
            <RotateCcw className="h-4 w-4" />
          </Button>
          <Segmented size="sm" value={speed} onChange={setSpeed} testId="route-playback-speed" options={[["1", "1×"], ["4", "4×"], ["16", "16×"]]} />
        </div>
      </div>
      {q.isLoading ? (
        <Loading rows={4} />
      ) : q.error ? (
        <ErrorBox error={q.error} />
      ) : (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-[1fr_300px]">
          <div className="h-[380px]">
            <MapCanvas markers={markers} lines={lines} testId="route-history-map" />
          </div>
          <div className="space-y-4">
            <div className="grid grid-cols-2 gap-3 rounded-xl border border-border p-3" data-testid="route-history-summary">
              <Kv label="Distance">{s ? `${s.distance_km} km` : "—"}</Kv>
              <Kv label="Points">{s?.point_count ?? 0}</Kv>
              <Kv label="First / last">{s?.first_time ? `${s.first_time} – ${s.last_time}` : "—"}</Kv>
              <Kv label="Stops">{s?.stops_count ?? 0}</Kv>
            </div>
            {pts.length ? (
              <div className="rounded-xl border border-border p-3" data-testid="route-playback-position">
                <input type="range" min={0} max={pts.length - 1} value={idx} onChange={(e) => setIdx(Number(e.target.value))} className="w-full accent-[hsl(var(--primary))]" aria-label="Playback position" data-testid="route-playback-slider" />
                <p className="mt-1 text-sm font-semibold">
                  {cur.time} · point {idx + 1} of {pts.length}
                </p>
                <p className="text-xs text-muted-foreground">
                  {cur.lat.toFixed(5)}, {cur.lng.toFixed(5)} {cur.accuracy != null ? `· ±${Math.round(cur.accuracy)} m` : ""}
                </p>
                {(cur.risk || []).map((r) => (
                  <Chip key={r} tone="error" className="mt-1">
                    {r}
                  </Chip>
                ))}
              </div>
            ) : (
              <Empty title="No location points for this day" hint="Points only exist while the employee was checked in with tracking on." />
            )}
            <div className="max-h-[180px] space-y-1.5 overflow-y-auto" data-testid="route-history-events">
              {(q.data?.events || []).map((e, i) => (
                <p key={i} className="text-xs">
                  <span className="font-semibold">{e.time}</span> <span className="text-muted-foreground">{e.label}</span>
                </p>
              ))}
            </div>
          </div>
        </div>
      )}
    </Modal>
  );
}
