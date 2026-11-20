import { useMemo, useState } from "react";
import { ChevronLeft, ChevronRight, FileUp, Plus, Shuffle, UserPlus, X } from "lucide-react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { useApi, useEmployees, useFilters, useSupervisorScope, useTeamFilter, useToday } from "@/lib/hooks";
import { queryClient } from "@/lib/query";
import { addDays, dayLabel, HEX, PRIORITY_TONE, weekStart } from "@/lib/fmt";
import { MapCanvas } from "@/lib/maps";
import { Banner, Chip, DemoBadge, Empty, ErrorBox, Loading, Modal, PageHeader, PriorityChip, Segmented, Select, StatusChip } from "@/components/common";
import { FocusNotice } from "@/components/filters";
import { DateInput } from "@/components/DateInput";
import { CalendarDay } from "@/components/schedule/CalendarDay";
import { CalendarWeek } from "@/components/schedule/CalendarWeek";
import { ImportDialog } from "@/components/ImportDialog";
import { MeetingDialog } from "@/components/MeetingDialog";
import { WorkloadDialog } from "@/components/WorkloadDialog";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuLabel, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";

const UNASSIGNED = "__unassigned";

function ListView({ items, selected, onToggle, onToggleAll, onOpen }) {
  if (!items.length) return <Empty title="No meetings in this range" />;
  const all = items.every((m) => selected.has(m.id));
  return (
    <div className="fp-card overflow-x-auto" data-testid="schedule-list-view">
      <table className="w-full">
        <thead>
          <tr>
            <th className="fp-th w-10">
              <Checkbox checked={all} onCheckedChange={() => onToggleAll(items, !all)} aria-label="Select all" data-testid="schedule-select-all" />
            </th>
            {["Date", "Time", "Customer", "Employee", "Priority", "Status", "Timing"].map((h) => (
              <th key={h} className="fp-th">{h}</th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-border">
          {items.map((m) => (
            <tr key={m.id} className="hover:bg-muted/50" data-testid={`schedule-list-row-${m.id}`}>
              <td className="fp-td">
                <Checkbox checked={selected.has(m.id)} onCheckedChange={() => onToggle(m.id)} aria-label={`Select ${m.customer?.name}`} data-testid={`schedule-list-select-${m.id}`} />
              </td>
              <td className="fp-td whitespace-nowrap">{dayLabel(m.date)}</td>
              <td className="fp-td whitespace-nowrap tabular-nums">{m.start_time}–{m.end_time}</td>
              <td className="fp-td">
                <button className="text-left font-semibold hover:underline" onClick={() => onOpen(m)} data-testid={`schedule-list-open-${m.id}`}>{m.customer?.name}</button>
                <p className="text-xs text-muted-foreground">{m.site?.name}</p>
              </td>
              <td className="fp-td">{m.unassigned ? <Chip tone="warning" plain>Unassigned</Chip> : m.employee?.name}</td>
              <td className="fp-td"><PriorityChip priority={m.priority} label={m.priority_label} /></td>
              <td className="fp-td"><StatusChip status={m.status} label={m.status_label} /></td>
              <td className="fp-td">
                <span className="flex items-center gap-1.5 text-xs font-semibold">{m.timing === "fixed" ? "Fixed" : "Flexible"} <DemoBadge show={m.is_demo} /></span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function MapView({ items, onOpen }) {
  const located = items.filter((m) => m.site?.lat != null);
  const markers = useMemo(() => located.map((m) => ({ id: m.id, lat: m.site.lat, lng: m.site.lng, color: HEX[PRIORITY_TONE[m.priority]], title: `${m.start_time} ${m.customer?.name}` })), [located]);
  return (
    <div className="grid h-[620px] grid-cols-1 gap-4 lg:grid-cols-[1fr_340px]" data-testid="schedule-map-view">
      <div className="fp-card p-2">
        <MapCanvas markers={markers} onMarkerClick={(id) => onOpen({ id })} testId="schedule-map" />
      </div>
      <ul className="fp-card divide-y divide-border overflow-y-auto">
        {items.length === 0 ? <Empty title="No meetings in this range" /> : null}
        {items.map((m) => (
          <li key={m.id}>
            <button onClick={() => onOpen(m)} className="w-full px-4 py-3 text-left hover:bg-muted/60">
              <span className="flex items-center justify-between gap-2 text-sm font-semibold">
                {m.customer?.name} <PriorityChip priority={m.priority} label={m.priority_label} />
              </span>
              <span className="text-xs text-muted-foreground">
                {dayLabel(m.date)} {m.start_time} · {m.unassigned ? "Unassigned" : m.employee?.name} {m.site?.lat == null ? "· No site location" : ""}
              </span>
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}

export default function Schedule() {
  const today = useToday();
  const f = useFilters({ view: "calendar", cal: "week" });
  const date = f.get("date") || today;
  const cal = f.get("cal");
  const view = f.get("view");
  const from = cal === "day" ? date : weekStart(date);
  const to = cal === "day" ? date : addDays(from, 6);
  const q = useApi(`/meetings?from=${from}&to=${to}`);
  const emps = useEmployees();
  const team = useTeamFilter(useSupervisorScope(f.get("supervisor_id")));
  const [selected, setSelected] = useState(new Set());
  const [fixedAsk, setFixedAsk] = useState(null);
  const [conflict, setConflict] = useState(null);
  const [bulkResult, setBulkResult] = useState(null);
  const [newOpen, setNewOpen] = useState(false);
  const [importOpen, setImportOpen] = useState(false);
  const [workloadOpen, setWorkloadOpen] = useState(false);

  const empRows = useMemo(() => (emps.data?.items || []).filter((u) => !team || team(u.id)).filter((u) => !f.get("employee_id") || u.id === f.get("employee_id")), [emps.data, team, f]);
  const items = useMemo(() => {
    const ok = new Set(empRows.map((u) => u.id));
    return (q.data?.items || []).filter((m) => m.unassigned || ok.has(m.employee?.id)).sort((a, b) => (a.date + a.start_time).localeCompare(b.date + b.start_time));
  }, [q.data, empRows]);
  const rows = useMemo(() => [{ id: UNASSIGNED, name: "Unassigned" }, ...empRows.map((u) => ({ id: u.id, name: u.name }))], [empRows]);
  const byRow = useMemo(() => {
    const out = {};
    items.forEach((m) => (out[m.unassigned ? UNASSIGNED : m.employee?.id] ||= []).push(m));
    return out;
  }, [items]);
  const byRowDay = useMemo(() => {
    const out = {};
    items.forEach((m) => (out[`${m.unassigned ? UNASSIGNED : m.employee?.id}|${m.date}`] ||= []).push(m));
    return out;
  }, [items]);

  const toggle = (id) => setSelected((s) => { const n = new Set(s); n.has(id) ? n.delete(id) : n.add(id); return n; });
  const toggleAll = (list, on) => setSelected((s) => { const n = new Set(s); list.forEach((m) => (on ? n.add(m.id) : n.delete(m.id))); return n; });
  const open = (m) => f.set({ visit: m.id });

  const move = async (m, body) => {
    try {
      const res = await api(`/web/visits/${m.id}/move`, { method: "POST", body });
      const who = body.employee_id && body.employee_id !== m.employee?.id ? `Reassigned to ${res.employee?.name}. ` : "";
      toast.success(`${who}Moved to ${dayLabel(res.date)} ${res.start_time}`);
      setFixedAsk(null);
      setConflict(null);
      queryClient.invalidateQueries();
    } catch (e) {
      if (e.status === 409 && !body.confirm_fixed && /fixed/i.test(e.message)) setFixedAsk({ m, body });
      else if (e.status === 409) setConflict({ m, body, message: e.message });
      else toast.error(e.message);
    }
  };

  // REQ-260/261: drag to another time or employee row; Fixed meetings ask first.
  const onDrop = (id, { rowId, date: d, start_time }) => {
    const m = items.find((x) => x.id === id);
    if (!m) return;
    const body = { date: d };
    if (start_time) body.start_time = start_time;
    if (rowId === UNASSIGNED) {
      if (!m.unassigned) return toast.error("Use Assign to… to choose an employee. A visit can't be unassigned by dragging.");
    } else if (rowId !== m.employee?.id) body.employee_id = rowId;
    const same = d === m.date && (!start_time || start_time === m.start_time) && !body.employee_id;
    if (same) return;
    if (m.timing === "fixed") return setFixedAsk({ m, body });
    move(m, body);
  };

  const bulkAssign = async (emp) => {
    try {
      const r = await api("/web/visits/bulk-assign", { method: "POST", body: { meeting_ids: [...selected], employee_id: emp.id } });
      setBulkResult({ ...r, employee: emp.name });
      setSelected(new Set());
      queryClient.invalidateQueries();
    } catch (e) {
      toast.error(e.message);
    }
  };

  const shift = (n) => f.set({ date: addDays(date, cal === "day" ? n : n * 7) });
  const nameOf = (mid) => (q.data?.items || []).find((m) => m.id === mid)?.customer?.name || mid;

  return (
    <div data-testid="schedule-page">
      <PageHeader
        title="Schedule"
        subtitle={cal === "day" ? dayLabel(date, { weekday: "long", day: "numeric", month: "long", year: "numeric" }) : `${dayLabel(from)} – ${dayLabel(to)}`}
        actions={
          <>
            <Button variant="outline" onClick={() => setWorkloadOpen(true)} data-testid="schedule-balance-workload-button"><Shuffle className="h-4 w-4" /> Balance workload</Button>
            <Button variant="outline" onClick={() => setImportOpen(true)} data-testid="schedule-import-button"><FileUp className="h-4 w-4" /> Import</Button>
            <Button onClick={() => setNewOpen(true)} data-testid="schedule-new-meeting-button"><Plus className="h-4 w-4" /> New meeting</Button>
          </>
        }
      >
        <div className="flex flex-wrap items-center gap-2 rounded-xl border border-border bg-card p-2.5 shadow-sm">
          <Segmented value={view} onChange={(v) => f.set({ view: v })} testId="schedule-view" options={[["calendar", "Calendar"], ["list", "List"], ["map", "Map"]]} />
          <Segmented value={cal} onChange={(v) => f.set({ cal: v })} testId="schedule-span" options={[["day", "Day"], ["week", "Week"]]} />
          <div className="flex items-center gap-1">
            <Button variant="ghost" size="icon" onClick={() => shift(-1)} aria-label="Previous" data-testid="schedule-prev-button"><ChevronLeft className="h-4 w-4" /></Button>
            <Button variant="outline" size="sm" onClick={() => f.set({ date: "" })} data-testid="schedule-today-button">Today</Button>
            <Button variant="ghost" size="icon" onClick={() => shift(1)} aria-label="Next" data-testid="schedule-next-button"><ChevronRight className="h-4 w-4" /></Button>
            <label htmlFor="schedule-date" className="sr-only">Date</label>
            <DateInput id="schedule-date" value={date} onCommit={(v) => f.set({ date: v })} data-testid="schedule-date-input" />
          </div>
          <Select id="schedule-employee-filter" data-testid="schedule-employee-filter" className="h-9 w-[170px]" value={f.get("employee_id")} onChange={(v) => f.set({ employee_id: v })} placeholder="All employees" options={empRows.length || !f.get("employee_id") ? (emps.data?.items || []).filter((u) => !team || team(u.id)).map((u) => [u.id, u.name]) : []} />
          <FocusNotice />
          <span className="ml-auto flex items-center gap-3 text-[11px] text-muted-foreground">
            {["urgent", "high", "medium", "low"].map((p) => (
              <span key={p} className="flex items-center gap-1 capitalize"><span className="h-2.5 w-1 rounded" style={{ background: HEX[PRIORITY_TONE[p]] }} />{p}</span>
            ))}
          </span>
        </div>
      </PageHeader>

      {selected.size ? (
        <div className="fade-up sticky top-[72px] z-20 mb-3 flex items-center gap-3 rounded-xl border border-ring/30 bg-card px-4 py-2.5 shadow-lg" data-testid="schedule-selection-bar">
          <span className="text-sm font-semibold" data-testid="schedule-selected-count">{selected.size} selected</span>
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button size="sm" data-testid="schedule-assign-to-button"><UserPlus className="h-4 w-4" /> Assign to…</Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent className="max-h-80 w-60 overflow-y-auto">
              <DropdownMenuLabel>Assign {selected.size} to</DropdownMenuLabel>
              {(emps.data?.items || []).filter((u) => !team || team(u.id)).map((u) => (
                <DropdownMenuItem key={u.id} onClick={() => bulkAssign(u)} data-testid={`schedule-assign-to-${u.id}`}>{u.name}</DropdownMenuItem>
              ))}
            </DropdownMenuContent>
          </DropdownMenu>
          <Button size="sm" variant="ghost" onClick={() => setSelected(new Set())} data-testid="schedule-clear-selection"><X className="h-4 w-4" /> Clear</Button>
          <span className="text-xs text-muted-foreground">Tip: drag a card onto another row or time to reschedule or reassign it.</span>
        </div>
      ) : null}

      <ErrorBox error={q.error} onRetry={q.refetch} />
      {q.isLoading ? (
        <Loading rows={8} />
      ) : view === "list" ? (
        <ListView items={items} selected={selected} onToggle={toggle} onToggleAll={toggleAll} onOpen={open} />
      ) : view === "map" ? (
        <MapView items={items} onOpen={open} />
      ) : cal === "day" ? (
        <CalendarDay rows={rows} byRow={byRow} date={date} onDrop={onDrop} selected={selected} onToggle={toggle} onOpen={open} />
      ) : (
        <CalendarWeek rows={rows} byRowDay={byRowDay} start={from} today={today} onDrop={onDrop} selected={selected} onToggle={toggle} onOpen={open} />
      )}

      <Modal open={!!fixedAsk} onOpenChange={(o) => !o && setFixedAsk(null)} title="Move fixed appointment?" testId="fixed-confirm-dialog"
        footer={<>
          <Button variant="outline" onClick={() => setFixedAsk(null)} data-testid="fixed-confirm-cancel">Cancel</Button>
          <Button onClick={() => move(fixedAsk.m, { ...fixedAsk.body, confirm_fixed: true })} data-testid="fixed-confirm-move">Move anyway</Button>
        </>}>
        <p className="text-sm" data-testid="fixed-confirm-message">This is a fixed appointment. Move it anyway?</p>
      </Modal>
      <Modal open={!!conflict} onOpenChange={(o) => !o && setConflict(null)} title="Schedule conflict" testId="conflict-dialog"
        footer={<>
          <Button variant="outline" onClick={() => setConflict(null)} data-testid="conflict-cancel">Cancel</Button>
          <Button onClick={() => move(conflict.m, { ...conflict.body, assign_anyway: true, confirm_fixed: conflict.body.confirm_fixed || conflict.m.timing === "fixed" })} data-testid="conflict-assign-anyway">Assign anyway</Button>
        </>}>
        <Banner tone="warning" testId="conflict-message">{conflict?.message}</Banner>
      </Modal>
      <Modal open={!!bulkResult} onOpenChange={(o) => !o && setBulkResult(null)} title={`Assign to ${bulkResult?.employee || ""}`} testId="bulk-result-dialog"
        footer={<Button onClick={() => setBulkResult(null)} data-testid="bulk-result-close">Done</Button>}>
        <Banner tone={bulkResult?.skipped?.length ? "warning" : "success"} testId="bulk-result-message">{bulkResult?.message}</Banner>
        {(bulkResult?.skipped || []).map((s) => (
          <p key={s.meeting_id} className="text-sm"><span className="font-semibold">{nameOf(s.meeting_id)}:</span> <span className="text-muted-foreground">{s.reason}</span></p>
        ))}
      </Modal>
      <MeetingDialog open={newOpen} onOpenChange={setNewOpen} />
      <ImportDialog open={importOpen} onOpenChange={setImportOpen} defaultKind="meetings" />
      <WorkloadDialog open={workloadOpen} onOpenChange={setWorkloadOpen} />
    </div>
  );
}
