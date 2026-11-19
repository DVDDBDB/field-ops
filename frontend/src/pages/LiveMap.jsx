import { useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Battery, History, MapPin, Search, X } from "lucide-react";
import { useApi, useBranches, useEmployees, useRegions, useSupervisorScope, useSupervisors, useTeamFilter, useToday } from "@/lib/hooks";
import { useSession } from "@/lib/auth";
import { queryClient } from "@/lib/query";
import { api } from "@/lib/api";
import { useSocket } from "@/lib/realtime";
import { HEX, LIVE_TONE } from "@/lib/fmt";
import { MapCanvas, MAPS_KEY } from "@/lib/maps";
import { Chip, Empty, ErrorBox, Kv, Loading, PageHeader, Select } from "@/components/common";
import { FocusNotice } from "@/components/filters";
import { RouteHistoryDialog } from "@/components/RouteHistoryDialog";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

const STATUSES = [
  ["moving", "Moving"],
  ["idle", "Idle"],
  ["no_signal", "No signal"],
  ["checked_out", "Checked out"],
  ["not_checked_in", "Not checked in"],
];

function EmployeeCard({ m, user, onClose, onHistory }) {
  const p = m.last_point;
  return (
    <div className="fp-card fade-up space-y-4 p-4" data-testid="employee-card">
      <div className="flex items-start justify-between gap-2">
        <div>
          <p className="font-semibold" data-testid="employee-card-name">
            {m.user.name}
          </p>
          <p className="text-xs text-muted-foreground">
            {m.user.employee_code} · {user?.manager?.name ? `Supervisor ${user.manager.name}` : ""}
          </p>
        </div>
        <button onClick={onClose} aria-label="Close card" className="rounded p-1 text-muted-foreground hover:bg-muted" data-testid="employee-card-close">
          <X className="h-4 w-4" />
        </button>
      </div>
      <div className="flex flex-wrap gap-1.5">
        <Chip tone={LIVE_TONE[m.status]} data-testid="employee-card-status">
          {m.status_label}
        </Chip>
        {(m.risk || []).map((r) => (
          <Chip key={r} tone="error" plain>
            {r}
          </Chip>
        ))}
      </div>
      <div className="grid grid-cols-2 gap-3">
        <Kv label="Last seen" testId="employee-card-last-seen">{p ? p.time : "No position yet"}</Kv>
        <Kv label="Accuracy">{p?.accuracy != null ? `±${Math.round(p.accuracy)} m` : "—"}</Kv>
        <Kv label="Checked in">{m.checked_in_at || "—"}</Kv>
        <Kv label="Checked out">{m.checked_out_at || "—"}</Kv>
        <Kv label="Distance today">{m.distance_km} km</Kv>
        <Kv label="Battery">
          {p?.battery != null ? (
            <span className="flex items-center gap-1">
              <Battery className="h-3.5 w-3.5" /> {Math.round(p.battery * 100)}%
            </span>
          ) : (
            "—"
          )}
        </Kv>
        {p ? <Kv label="Position">{`${p.lat.toFixed(5)}, ${p.lng.toFixed(5)}`}</Kv> : null}
      </div>
      <Button className="w-full" variant="outline" onClick={onHistory} data-testid="employee-card-route-history-button">
        <History className="h-4 w-4" /> Route history
      </Button>
    </div>
  );
}

export default function LiveMap() {
  const s = useSession();
  const today = useToday();
  const [sp, setSp] = useSearchParams();
  const [q, setQ] = useState("");
  const [region, setRegion] = useState("");
  const [branch, setBranch] = useState("");
  const [sup, setSup] = useState("");
  const [status, setStatus] = useState("");
  const [history, setHistory] = useState(false);
  const selected = sp.get("focus");
  const live = useApi("/tracking/live", { refetchInterval: 30000 });
  const fences = useApi("/geofences");
  const emps = useEmployees();
  const regions = useRegions();
  const branches = useBranches();
  const sups = useSupervisors();
  const team = useTeamFilter(useSupervisorScope(sup));
  const usersById = useMemo(() => Object.fromEntries((emps.data?.items || []).map((u) => [u.id, u])), [emps.data]);

  // REQ-245: live markers via WebSocket (merge by user id); REST poll stays as a fallback.
  useSocket((msg) => {
    if (msg.type !== "position" || !msg.marker) return;
    queryClient.setQueryData(["/tracking/live"], (old) => {
      if (!old) return old;
      const items = old.items || [];
      const i = items.findIndex((x) => x.user.id === msg.marker.user.id);
      const next = i >= 0 ? items.map((x, j) => (j === i ? msg.marker : x)) : [...items, msg.marker];
      return { ...old, items: next };
    });
  });

  const items = useMemo(
    () =>
      (live.data?.items || []).filter((m) => {
        const u = usersById[m.user.id];
        if (team && !team(m.user.id)) return false;
        if (region && !(m.user.region_ids || []).includes(region)) return false;
        if (branch && u?.branch_id !== branch) return false;
        if (status && m.status !== status) return false;
        if (q && !m.user.name.toLowerCase().includes(q.toLowerCase())) return false;
        return true;
      }),
    [live.data, usersById, team, region, branch, status, q],
  );
  const sel = (live.data?.items || []).find((m) => m.user.id === selected);

  // Today's travelled routes as lines (only fetched when the map can actually draw them).
  const routeIds = MAPS_KEY ? items.filter((m) => m.last_point).map((m) => m.user.id) : [];
  const routes = useApi(routeIds.length ? `routes:${routeIds.join(",")}:${today}` : null, {
    queryFn: () =>
      Promise.all(routeIds.map((id) => api(`/tracking/users/${id}/route?date=${today}`).catch(() => null))),
    refetchInterval: 60000,
  });

  const markers = useMemo(
    () => items.filter((m) => m.last_point).map((m) => ({ id: m.user.id, lat: m.last_point.lat, lng: m.last_point.lng, color: HEX[LIVE_TONE[m.status]], title: `${m.user.name} · ${m.status_label}` })),
    [items],
  );
  const lines = useMemo(
    () => (routes.data || []).filter(Boolean).map((r) => ({ id: r.user.id, path: r.points.map((p) => ({ lat: p.lat, lng: p.lng })), color: HEX.info })),
    [routes.data],
  );
  const circles = useMemo(() => (fences.data?.items || []).map((g) => ({ id: g.id, lat: g.lat, lng: g.lng, radius: g.radius_m, color: g.type === "work_area" ? HEX.info : "#2B4232" })), [fences.data]);
  const focusPoint = sel?.last_point ? { lat: sel.last_point.lat, lng: sel.last_point.lng } : sp.get("lat") ? { lat: Number(sp.get("lat")), lng: Number(sp.get("lng")) } : null;
  const select = (id) => setSp((p) => { const n = new URLSearchParams(p); if (id) n.set("focus", id); else { n.delete("focus"); n.delete("lat"); n.delete("lng"); } return n; }, { replace: true });

  return (
    <div data-testid="live-map-page">
      <PageHeader title="Live map" subtitle={`${live.data?.date || today} · ${live.data?.items?.length ?? 0} checked in today · ${live.data?.not_checked_in ?? 0} not checked in`}>
        <div className="flex flex-wrap items-center gap-2 rounded-xl border border-border bg-card p-2.5 shadow-sm">
          <Select id="live-region-filter" data-testid="live-region-filter" className="h-9 w-[150px]" value={region} onChange={setRegion} placeholder="All regions" options={(regions.data?.items || []).map((r) => [r.id, r.name])} />
          <Select id="live-branch-filter" data-testid="live-branch-filter" className="h-9 w-[150px]" value={branch} onChange={setBranch} placeholder="All branches" options={(branches.data?.items || []).map((r) => [r.id, r.name])} />
          {s.user.role !== "supervisor" ? (
            <Select id="live-supervisor-filter" data-testid="live-supervisor-filter" className="h-9 w-[170px]" value={sup} onChange={setSup} placeholder="All supervisors" options={(sups.data?.items || []).map((r) => [r.id, r.name])} />
          ) : null}
          <Select id="live-status-filter" data-testid="live-status-filter" className="h-9 w-[150px]" value={status} onChange={setStatus} placeholder="All statuses" options={STATUSES} />
          <FocusNotice />
          <div className="ml-auto flex items-center gap-3 text-xs text-muted-foreground">
            {STATUSES.slice(0, 4).map(([k, l]) => (
              <span key={k} className="flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-full" style={{ background: HEX[LIVE_TONE[k]] }} /> {l}
              </span>
            ))}
          </div>
        </div>
      </PageHeader>
      <ErrorBox error={live.error} onRetry={live.refetch} />
      <div className="grid h-[calc(100vh-230px)] min-h-[560px] grid-cols-1 gap-4 lg:grid-cols-[1fr_340px]">
        <div className="fp-card relative overflow-hidden p-2">
          <MapCanvas markers={markers} lines={lines} circles={circles} focus={focusPoint} onMarkerClick={select} testId="live-map-canvas" />
        </div>
        <div className="flex min-h-0 flex-col gap-3">
          {sel ? <EmployeeCard m={sel} user={usersById[sel.user.id]} onClose={() => select(null)} onHistory={() => setHistory(true)} /> : null}
          {selected && !sel && !live.isLoading ? (
            <div className="fp-card space-y-2 p-4" data-testid="employee-card-no-live">
              <p className="text-sm font-semibold">{usersById[selected]?.name || "This employee"} has no live position today</p>
              <p className="text-xs text-muted-foreground">{"They haven't checked in today, so there is nothing live to show."}{sp.get("lat") ? " The map is focused on the exception location." : ""}</p>
              <Button size="sm" variant="outline" onClick={() => setHistory(true)} data-testid="employee-card-route-history-button"><History className="h-4 w-4" /> Route history</Button>
            </div>
          ) : null}
          <div className="fp-card flex min-h-0 flex-1 flex-col">
            <div className="relative border-b border-border p-3">
              <Search className="pointer-events-none absolute left-6 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
              <label htmlFor="live-search" className="sr-only">
                Search employees
              </label>
              <input id="live-search" className="fp-input h-9 pl-9" placeholder="Search employees" value={q} onChange={(e) => setQ(e.target.value)} data-testid="live-search-input" />
            </div>
            <ul className="min-h-0 flex-1 divide-y divide-border overflow-y-auto" data-testid="live-side-list">
              {live.isLoading ? <Loading /> : null}
              {!live.isLoading && items.length === 0 ? <Empty title="No matching employees" hint="Only employees who checked in today appear here." /> : null}
              {items.map((m) => (
                <li key={m.user.id}>
                  <button
                    onClick={() => select(m.user.id)}
                    data-testid={`live-row-${m.user.id}`}
                    className={cn("flex w-full items-center gap-3 px-4 py-3 text-left transition-colors hover:bg-muted/60", selected === m.user.id && "bg-accent")}
                  >
                    <span className="h-2.5 w-2.5 shrink-0 rounded-full" style={{ background: HEX[LIVE_TONE[m.status]] }} />
                    <span className="min-w-0 flex-1">
                      <span className="block truncate text-sm font-semibold">{m.user.name}</span>
                      <span className="flex items-center gap-1 text-xs text-muted-foreground">
                        <MapPin className="h-3 w-3" /> {m.last_point ? `Last seen ${m.last_point.time}` : "No position"} · {m.distance_km} km
                      </span>
                    </span>
                    <Chip tone={LIVE_TONE[m.status]} plain>
                      {m.status_label}
                    </Chip>
                  </button>
                </li>
              ))}
            </ul>
          </div>
        </div>
      </div>
      <RouteHistoryDialog user={sel?.user || (selected && usersById[selected] ? { id: selected, name: usersById[selected].name } : null)} open={history && !!selected} onOpenChange={setHistory} />
    </div>
  );
}
