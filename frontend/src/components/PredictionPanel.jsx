import { Activity } from "lucide-react";
import { useApi } from "@/lib/hooks";
import { Banner, Chip } from "@/components/common";

// REQ-305…309: live ETA prediction for today's plan; shows the backend's "Prediction unavailable" state as-is.
export function PredictionPanel({ employeeId }) {
  const q = useApi(`/plans/${employeeId}/today/prediction`, { refetchInterval: 120000 });
  const p = q.data;
  if (!p || p.hidden) return null;
  if (!p.available) return <Banner tone="neutral" testId="plan-prediction-unavailable">{p.message || "Prediction unavailable"}</Banner>;
  if (!p.stops?.length) return null;
  return (
    <div className="rounded-xl border border-border p-4" data-testid="plan-prediction">
      <p className="mb-2 flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-muted-foreground"><Activity className="h-3.5 w-3.5" /> Live prediction</p>
      <ul className="space-y-1.5">
        {p.stops.map((s) => (
          <li key={s.meeting_id} className="flex flex-wrap items-center gap-2 text-sm" data-testid={`plan-prediction-${s.meeting_id}`}>
            <span className="w-12 font-semibold tabular-nums">{s.start_time}</span>
            <span className="flex-1 truncate">{s.customer}</span>
            <span className="text-xs text-muted-foreground">ETA {s.eta}</span>
            {s.late_min > 0 ? <Chip tone="warning" plain>Likely late {s.late_min} min</Chip> : <Chip tone="success" plain>On time</Chip>}
            {s.fits_day === false ? <Chip tone="error" plain>Likely to miss</Chip> : null}
          </li>
        ))}
      </ul>
    </div>
  );
}
