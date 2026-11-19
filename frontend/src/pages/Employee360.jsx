import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, History, Mail, Pencil, Phone } from "lucide-react";
import { useApi, useBranches, useDepartments, useFilters } from "@/lib/hooks";
import { ATT_TONE, dayLabel, HEX, LIVE_TONE } from "@/lib/fmt";
import { MapCanvas } from "@/lib/maps";
import { Avatar, Card, Chip, DemoBadge, Empty, ErrorBox, Kv, Loading, PriorityChip, StatusChip } from "@/components/common";
import { RouteHistoryDialog } from "@/components/RouteHistoryDialog";
import { PersonDialog } from "@/components/people/PersonDialogs";
import { PredictionPanel } from "@/components/PredictionPanel";
import { Button } from "@/components/ui/button";

export default function Employee360() {
  const { id } = useParams();
  const f = useFilters({});
  const q = useApi(`/web/employees/${id}/360`);
  const person = useApi(`/users/${id}`);
  const branches = useBranches();
  const deps = useDepartments();
  const [history, setHistory] = useState(null);
  const [edit, setEdit] = useState(false);
  if (q.isLoading) return <Loading rows={8} />;
  if (q.error) return <ErrorBox error={q.error} onRetry={q.refetch} />;
  const d = q.data;
  const p = d.profile;
  const live = d.live;
  const pt = live?.last_point;
  const branch = (branches.data?.items || []).find((b) => b.id === p.branch_id)?.name;
  const dept = (deps.data?.items || []).find((b) => b.id === p.department_id)?.name;
  const plan = d.today_plan;
  const att = d.attendance_30_days || [];

  return (
    <div data-testid="employee-360-page">
      <Link to="/people" className="mb-3 inline-flex items-center gap-1 text-sm font-medium text-muted-foreground hover:text-foreground"><ArrowLeft className="h-4 w-4" /> People</Link>
      <div className="fp-card fade-up mb-6 flex flex-wrap items-center gap-5 p-6">
        <Avatar name={p.name} className="h-14 w-14 text-base" />
        <div className="min-w-0 flex-1">
          <h1 className="flex items-center gap-3 text-2xl font-bold tracking-tight" data-testid="page-title">{p.name} <DemoBadge show={p.is_demo} /></h1>
          <p className="mt-1 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-muted-foreground">
            <span>{p.role_label} · {p.employee_code}</span>
            <span className="flex items-center gap-1"><Mail className="h-3.5 w-3.5" /> {p.email}</span>
            {p.phone ? <span className="flex items-center gap-1"><Phone className="h-3.5 w-3.5" /> {p.phone}</span> : null}
          </p>
        </div>
        <div className="flex gap-2">
          {person.data?.can?.edit ? <Button variant="outline" onClick={() => setEdit(true)} data-testid="employee-360-edit-button"><Pencil className="h-4 w-4" /> Edit</Button> : null}
          <Button onClick={() => setHistory(d.route_history_dates?.[0] || "")} data-testid="employee-360-route-history-button"><History className="h-4 w-4" /> Route history</Button>
        </div>
      </div>
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
        <div className="space-y-6">
          <Card title="Profile" testId="employee-360-profile">
            <div className="grid grid-cols-2 gap-4">
              <Kv label="Primary supervisor" testId="employee-360-supervisor">{p.manager?.name}</Kv>
              <Kv label="Additional supervisors">{p.additional_supervisors?.map((a) => a.name).join(", ") || "—"}</Kv>
              <Kv label="Region">{p.regions?.map((r) => r.name).join(", ") || "—"}</Kv>
              <Kv label="Status"><Chip tone={p.status === "active" ? "success" : "neutral"} className="capitalize">{p.status}</Chip></Kv>
              <Kv label="Branch" testId="employee-360-branch">{branch || "—"}</Kv>
              <Kv label="Department" testId="employee-360-department">{dept || "—"}</Kv>
            </div>
          </Card>
          <Card title="Today's status & position" testId="employee-360-today">
            <div className="mb-4 flex flex-wrap items-center gap-2">
              <Chip tone={LIVE_TONE[live?.status] || "neutral"} data-testid="employee-360-status">{live?.status_label || "Not checked in"}</Chip>
              {(live?.risk || []).map((r) => <Chip key={r} tone="error" plain>{r}</Chip>)}
            </div>
            <div className="mb-4 grid grid-cols-2 gap-4">
              <Kv label="Checked in">{live?.checked_in_at || "—"}</Kv>
              <Kv label="Checked out">{live?.checked_out_at || "—"}</Kv>
              <Kv label="Last seen">{pt ? pt.time : "No position yet"}</Kv>
              <Kv label="Distance today">{live ? `${live.distance_km} km` : "—"}</Kv>
            </div>
            <div className="h-[200px]">
              {pt ? <MapCanvas markers={[{ id: p.id, lat: pt.lat, lng: pt.lng, color: HEX[LIVE_TONE[live.status]], title: p.name }]} testId="employee-360-map" /> : <Empty title="No position today" hint="A position appears once they check in with tracking on." />}
            </div>
          </Card>
        </div>
        <div className="space-y-6 xl:col-span-2">
          <Card title={`Today's plan${plan ? ` · ${plan.status_label || ""}` : ""}`} bodyClass="p-0" testId="employee-360-plan" action={<Link to={`/plans?employee=${p.id}&date=${plan?.date || ""}`} className="text-xs font-semibold text-primary hover:underline" data-testid="employee-360-open-plan">Open plan →</Link>}>
            {!plan?.stops?.length ? <Empty title="No visits planned today" /> : (
              <ol className="divide-y divide-border">
                {plan.stops.map((s) => (
                  <li key={s.meeting.id}>
                    <button className="flex w-full items-center gap-3 px-5 py-3 text-left hover:bg-muted/60" onClick={() => f.set({ visit: s.meeting.id })}>
                      <span className="flex h-6 w-6 items-center justify-center rounded-full bg-secondary text-xs font-bold">{s.position}</span>
                      <span className="w-14 text-xs font-semibold tabular-nums">{s.meeting.start_time}</span>
                      <span className="flex-1 truncate text-sm font-medium">{s.meeting.customer?.name}</span>
                      <PriorityChip priority={s.meeting.priority} label={s.meeting.priority_label} />
                      <StatusChip status={s.meeting.status} label={s.meeting.status_label} />
                    </button>
                  </li>
                ))}
              </ol>
            )}
            <div className="border-t border-border p-4"><PredictionPanel employeeId={p.id} /></div>
            {plan?.route_error ? <p className="border-t border-border px-5 py-2.5 text-xs text-muted-foreground">{plan.route_error}</p> : null}
          </Card>
          <div className="grid grid-cols-1 gap-6 2xl:grid-cols-2">
            <Card title="Recent visits" bodyClass="p-0" testId="employee-360-visits">
              {!d.recent_visits?.length ? <Empty title="No recent visits" /> : (
                <ul className="divide-y divide-border">
                  {d.recent_visits.map((m) => (
                    <li key={m.id}><button className="flex w-full items-center gap-3 px-5 py-3 text-left hover:bg-muted/60" onClick={() => f.set({ visit: m.id })} data-testid={`employee-360-visit-${m.id}`}>
                      <span className="w-24 text-xs font-semibold">{dayLabel(m.date)}</span><span className="flex-1 truncate text-sm">{m.customer?.name}</span><StatusChip status={m.status} label={m.status_label} />
                    </button></li>
                  ))}
                </ul>
              )}
            </Card>
            <Card title="Open follow-ups" bodyClass="p-0" testId="employee-360-follow-ups">
              {!d.open_follow_ups?.length ? <Empty title="No open follow-ups" /> : (
                <ul className="divide-y divide-border">
                  {d.open_follow_ups.map((x) => (
                    <li key={x.id} className="px-5 py-3 text-sm"><p className="font-medium">{x.customer?.name}: {x.remarks}</p><p className={`text-xs ${x.overdue ? "font-semibold text-[var(--c-error)]" : "text-muted-foreground"}`}>{x.date} {x.time} {x.overdue ? "· Overdue" : ""}</p></li>
                  ))}
                </ul>
              )}
            </Card>
          </div>
          <Card title="Attendance — last 30 days" testId="employee-360-attendance">
            {!att.length ? <Empty title="No attendance yet" /> : (
              <div className="grid grid-cols-6 gap-2 md:grid-cols-10">
                {att.map((a) => (
                  <div key={a.date} title={`${a.date}: ${a.status_label}${a.working_hours ? ` · ${a.working_hours}` : ""}`} className={`tone-${ATT_TONE[a.status] || "neutral"} rounded-lg px-2 py-1.5 text-center`} data-testid={`employee-360-att-${a.date}`}>
                    <p className="text-[10px] font-semibold">{dayLabel(a.date, { day: "numeric", month: "short" })}</p>
                    <p className="text-[10px] tabular-nums">{a.working_hours || a.status_label?.split(" ").map((w) => w[0]).join("")}</p>
                  </div>
                ))}
              </div>
            )}
          </Card>
          <Card title="Route history" testId="employee-360-route-dates">
            {!d.route_history_dates?.length ? <Empty title="No route history" hint="Days with tracked locations appear here." /> : (
              <div className="flex flex-wrap gap-2">
                {d.route_history_dates.map((dt) => <Button key={dt} size="sm" variant="outline" onClick={() => setHistory(dt)} data-testid={`employee-360-route-${dt}`}>{dayLabel(dt)}</Button>)}
              </div>
            )}
          </Card>
        </div>
      </div>
      <RouteHistoryDialog user={{ id: p.id, name: p.name }} open={history !== null} initialDate={history || undefined} onOpenChange={(o) => !o && setHistory(null)} />
      <PersonDialog open={edit} onOpenChange={setEdit} person={person.data} />
    </div>
  );
}
