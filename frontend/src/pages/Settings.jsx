import { useEffect, useState } from "react";
import { Plus, RotateCcw, Trash2 } from "lucide-react";
import { api } from "@/lib/api";
import { useApi, useFilters, useRun } from "@/lib/hooks";
import { useAuth } from "@/lib/auth";
import { Banner, Card, DemoBadge, ErrorBox, Field, Loading, PageHeader, Select, Spinner } from "@/components/common";
import { Button } from "@/components/ui/button";
import { Switch } from "@/components/ui/switch";
import { cn } from "@/lib/utils";
import { Holidays, Integrations, LeaveTypes, TaskTypesForms } from "@/pages/settings/Phase8Settings";

const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const NUM = {
  interval_s: ["Location interval (seconds)"], min_distance_m: ["Minimum movement (m)"], inactivity_min: ["Inactivity alert after (min)"], low_accuracy_m: ["Low accuracy above (m)"],
  no_signal_extra_min: ["No-signal grace (min)"], outside_work_area_min: ["Outside work area after (min)"], poor_accuracy_min: ["Poor accuracy for (min)"], missed_visit_grace_min: ["Missed visit after (min)"],
  missed_checkin_min: ["Missed check-in after start (min)", "Default 30"], late_tolerance_min: ["Late tolerance (min)", "Default 10"], report_threshold_min: ["Report threshold after departure (min)", "Default 120"],
  escalation_employee_min: ["Escalate to supervisor after (min)", "Unacknowledged alert window, default 120"], escalation_supervisor_min: ["Escalate to Regional Manager / Admin after (min)", "Default 240"],
  unproductive_min_visits: ["Unproductive: fewer visits than"], unproductive_idle_min: ["Unproductive: idle more than (min)"],
  daily_summary_offset_min: ["Daily summary after working day ends (min)", "Default 30"], briefing_offset_min: ["End-of-day AI briefing after day ends (min)", "Default 45"],
  geofence_radius_m: ["Default check-in radius (m)", "Arrival/departure must be within this distance of the site"], follow_up_reminder_min: ["Follow-up reminder before (min)"],
  max_break_min: ["Maximum break (min)", "Longer breaks raise “Long break: N min” to the supervisor. Default 60"], ask_ai_rate_per_hour: ["Ask AI messages per user per hour", "Default 30"],
};
const EXPENSE_LIMITS = ["Fuel", "Food", "Lodging", "Parking/Toll", "Other"];
const AI = [["why_order", "Why this order"], ["plan_ai", "Plan with AI"], ["dispatch_reason", "Dispatcher AI reason"], ["fill_ai", "Fill with AI"], ["follow_up_suggestions", "Follow-up suggestions"],
  ["assistant", "Supervisor Assistant"], ["predictive", "Predictive Alerts"], ["customer_insights", "Customer Insights"], ["ai_summaries", "AI summaries"], ["analytics_insights", "Analytics insights"], ["ask_ai", "Ask AI"]];

function Toggle({ id, label, hint, checked, onChange, disabled }) {
  return (
    <div className="flex items-center justify-between gap-4 rounded-lg border border-border px-4 py-3">
      <label htmlFor={id} className="text-sm"><span className="font-semibold">{label}</span>{hint ? <span className="block text-xs text-muted-foreground">{hint}</span> : null}</label>
      <Switch id={id} checked={!!checked} onCheckedChange={onChange} disabled={disabled} data-testid={id} />
    </div>
  );
}

/** One settings section backed by PUT /tracking/settings with only its own keys. */
function SettingsSection({ title, keys, s, editable, render, testId }) {
  const { refresh } = useAuth();
  const { busy, run } = useRun();
  const [v, setV] = useState({});
  const keyStr = keys.join(",");
  useEffect(() => setV(Object.fromEntries(keyStr.split(",").map((k) => [k, s[k]]))), [s, keyStr]);
  const set = (p) => setV((x) => ({ ...x, ...p }));
  const save = () => run("save", () => api("/tracking/settings", { method: "PUT", body: v }), `${title} saved`).then(refresh).catch(() => null);
  const reset = () => setV(Object.fromEntries(keys.map((k) => [k, s.defaults?.[k] ?? s[k]])));
  return (
    <Card title={title} testId={testId} action={editable ? <Button size="sm" variant="ghost" onClick={reset} data-testid={`${testId}-defaults`}><RotateCcw className="h-3.5 w-3.5" /> Defaults</Button> : null}>
      {!editable ? <div className="mb-4"><Banner tone="info">Only Admins and Super Admins can change these settings.</Banner></div> : null}
      <fieldset disabled={!editable} className="space-y-4">{render(v, set)}</fieldset>
      {editable ? <div className="mt-5 flex justify-end"><Button onClick={save} disabled={!!busy} data-testid={`${testId}-save`}>{busy ? <Spinner /> : null} Save</Button></div> : null}
    </Card>
  );
}

const nums = (keys, v, set) => (
  <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
    {keys.map((k) => (
      <Field key={k} label={NUM[k][0]} hint={NUM[k][1]} htmlFor={`set-${k}`}>
        <input id={`set-${k}`} type="number" className="fp-input" value={v[k] ?? ""} onChange={(e) => set({ [k]: e.target.value === "" ? "" : Number(e.target.value) })} data-testid={`settings-${k}-input`} />
      </Field>
    ))}
  </div>
);

function Company() {
  const { session, refresh } = useAuth();
  const c = useApi("/company");
  const opts = useApi("/company/options");
  const { busy, run } = useRun();
  const [v, setV] = useState(null);
  useEffect(() => c.data && setV({ name: c.data.name, timezone: c.data.timezone, currency: c.data.currency }), [c.data]);
  const editable = session.capabilities.edit_company;
  if (!v) return <Loading rows={3} />;
  return (
    <Card title={<span className="flex items-center gap-2">Company profile <DemoBadge show={c.data?.is_demo} /></span>} testId="settings-company">
      <fieldset disabled={!editable} className="grid grid-cols-1 gap-4 md:grid-cols-3">
        <Field label="Company name" htmlFor="co-name"><input id="co-name" className="fp-input" value={v.name} onChange={(e) => setV({ ...v, name: e.target.value })} data-testid="settings-company-name-input" /></Field>
        <Field label="Timezone" htmlFor="co-tz"><Select id="co-tz" data-testid="settings-company-timezone" value={v.timezone} onChange={(x) => setV({ ...v, timezone: x })} options={(opts.data?.timezones || [v.timezone]).map((t) => [t, t])} /></Field>
        <Field label="Currency" htmlFor="co-cur"><Select id="co-cur" data-testid="settings-company-currency" value={v.currency} onChange={(x) => setV({ ...v, currency: x })} options={(opts.data?.currencies || [v.currency]).map((t) => [t, t])} /></Field>
      </fieldset>
      {editable ? <div className="mt-5 flex justify-end"><Button onClick={() => run("co", () => api("/company", { method: "PATCH", body: v }), "Company saved").then(refresh).catch(() => null)} disabled={!!busy} data-testid="settings-company-save">Save</Button></div>
        : <p className="mt-4 text-xs text-muted-foreground">Only the Super Admin can edit the company profile.</p>}
    </Card>
  );
}

function Permissions() {
  const { session } = useAuth();
  const q = useApi("/permissions");
  const { busy, run } = useRun();
  if (q.isLoading) return <Loading rows={4} />;
  return (
    <Card title="Permissions" testId="settings-permissions">
      <ErrorBox error={q.error} />
      <div className="space-y-2">
        {(q.data?.items || []).map((p) => (
          <Toggle key={p.key} id={`permission-${p.key}`} label={`${p.label}`} hint={`${p.role_label} · ${p.description}`} checked={p.enabled} disabled={!!busy || (p.key === "admins_manage_permissions" && session.user.role !== "super_admin")}
            onChange={(en) => run(p.key, () => api(`/permissions/${p.key}`, { method: "PUT", body: { enabled: en } }), `${en ? "Turned on" : "Turned off"}: ${p.label}`).catch(() => null)} />
        ))}
      </div>
    </Card>
  );
}

function Categories({ editable }) {
  const q = useApi("/customer-categories");
  const { busy, run } = useRun();
  const [name, setName] = useState("");
  return (
    <Card title="Customer categories" testId="settings-categories">
      <div className="flex flex-wrap gap-2">
        {(q.data?.items || []).map((c) => (
          <span key={c} className="chip tone-neutral chip-plain py-1 text-sm" data-testid={`category-${c}`}>
            {c}
            {editable ? <button aria-label={`Delete ${c}`} onClick={() => run("del", () => api(`/customer-categories/${encodeURIComponent(c)}`, { method: "DELETE" }), "Category removed").catch(() => null)} className="hover:text-[var(--c-error)]" data-testid={`category-delete-${c}`}><Trash2 className="h-3 w-3" /></button> : null}
          </span>
        ))}
      </div>
      {editable ? (
        <form className="mt-4 flex max-w-md gap-2" onSubmit={(e) => { e.preventDefault(); run("add", () => api("/customer-categories", { method: "POST", body: { name } }), "Category added").then(() => setName("")).catch(() => null); }}>
          <label htmlFor="new-category" className="sr-only">New category</label>
          <input id="new-category" className="fp-input" placeholder="New category" value={name} onChange={(e) => setName(e.target.value)} data-testid="category-name-input" />
          <Button type="submit" disabled={!name.trim() || !!busy} data-testid="category-add-button"><Plus className="h-4 w-4" /> Add</Button>
        </form>
      ) : null}
    </Card>
  );
}

function Retention({ s }) {
  const disc = useApi("/consent/disclosure");
  return (
    <SettingsSection title="Location data retention" keys={["location_retention_days"]} s={s} editable testId="settings-retention" render={(v, set) => (
      <>
        <Field label="Keep location history for (days)" hint="30–730 days. Older points are deleted daily and each purge is logged in the audit log." htmlFor="set-retention">
          <input id="set-retention" type="number" min={30} max={730} className="fp-input max-w-[200px]" value={v.location_retention_days ?? ""} onChange={(e) => set({ location_retention_days: Number(e.target.value) })} data-testid="settings-retention-input" />
        </Field>
        <div>
          <p className="mb-1.5 text-xs font-semibold text-muted-foreground">Consent disclosure shown to employees</p>
          <p className="rounded-lg bg-muted/60 p-3 text-sm" data-testid="settings-disclosure-text">{disc.data?.text || "—"}</p>
        </div>
      </>
    )} />
  );
}

export default function Settings() {
  const { session } = useAuth();
  const f = useFilters({ section: "company" });
  const q = useApi("/tracking/settings");
  const role = session.user.role;
  const isSA = role === "super_admin";
  const editable = isSA || role === "admin";
  const sections = [
    ["company", "Company"], ["tracking", "Tracking"], ["radius", "GPS radius"], ["routes", "Route preferences"], ["alerts", "Alerts & summaries"],
    session.capabilities.manage_permissions && ["permissions", "Permissions"], ["categories", "Categories"],
    ["leave", "Leave & holidays"], ["expenses", "Expenses"], ["task-types", "Task types & forms"], editable && ["integrations", "Integrations"],
    isSA && ["ai", "AI features"], isSA && ["retention", "Location retention"],
  ].filter(Boolean);
  const sec = sections.find(([k]) => k === f.get("section"))?.[0] || "company";
  const s = q.data;

  const body = () => {
    if (sec === "company") return <Company />;
    if (sec === "permissions") return <Permissions />;
    if (sec === "categories") return <Categories editable={editable} />;
    if (sec === "task-types") return <TaskTypesForms editable={editable} />;
    if (sec === "integrations") return <Integrations editable={editable} />;
    if (!s) return q.error ? <ErrorBox error={q.error} /> : <Loading rows={5} />;
    if (sec === "leave")
      return (
        <div className="space-y-6">
          <LeaveTypes editable={editable} />
          <Holidays editable={editable} />
          <SettingsSection key="br" title="Breaks" testId="settings-breaks" s={s} editable={editable} keys={["max_break_min"]} render={(v, set) => nums(["max_break_min"], v, set)} />
        </div>
      );
    if (sec === "expenses")
      return <SettingsSection key="ex" title="Expense rates & limits" testId="settings-expenses" s={s} editable={editable} keys={["expense_rates", "expense_limits"]} render={(v, set) => (
        <>
          <p className="text-[11px] font-bold uppercase tracking-wider text-muted-foreground">Travel allowance rate (₹ per GPS km)</p>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            {[["two_wheeler", "Two-wheeler"], ["car", "Car"]].map(([k, l]) => (
              <Field key={k} label={`${l} (₹/km)`} htmlFor={`set-rate-${k}`}>
                <input id={`set-rate-${k}`} type="number" min={0} step="0.5" className="fp-input" value={v.expense_rates?.[k] ?? ""} onChange={(e) => set({ expense_rates: { ...v.expense_rates, [k]: e.target.value === "" ? "" : Number(e.target.value) } })} data-testid={`settings-rate-${k}-input`} />
              </Field>
            ))}
          </div>
          <p className="text-xs text-muted-foreground">New claims use the new rate. Existing claims keep theirs.</p>
          <p className="text-[11px] font-bold uppercase tracking-wider text-muted-foreground">Daily policy limit per type (₹)</p>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
            {EXPENSE_LIMITS.map((k) => (
              <Field key={k} label={k} htmlFor={`set-limit-${k}`}>
                <input id={`set-limit-${k}`} type="number" min={0} className="fp-input" value={v.expense_limits?.[k] ?? ""} onChange={(e) => set({ expense_limits: { ...v.expense_limits, [k]: e.target.value === "" ? "" : Number(e.target.value) } })} data-testid={`settings-limit-${k.replace("/", "-")}-input`} />
              </Field>
            ))}
          </div>
          <p className="text-xs text-muted-foreground">Claims above the limit are flagged “Over policy limit” for approvers, not blocked.</p>
        </>
      )} />;
    if (sec === "tracking")
      return <SettingsSection key="t" title="Tracking" testId="settings-tracking" s={s} editable={editable} keys={["working_days", "start", "end", "interval_s", "min_distance_m", "inactivity_min", "low_accuracy_m", "no_signal_extra_min", "outside_work_area_min", "poor_accuracy_min", "missed_visit_grace_min"]} render={(v, set) => (
        <>
          <div>
            <p className="mb-1.5 text-xs font-semibold text-muted-foreground">Working days (Asia/Kolkata)</p>
            <div className="flex flex-wrap gap-1.5">
              {DAYS.map((d, i) => {
                const on = (v.working_days || []).includes(i);
                return <button type="button" key={d} aria-pressed={on} onClick={() => set({ working_days: on ? v.working_days.filter((x) => x !== i) : [...(v.working_days || []), i].sort() })} data-testid={`settings-day-${i}`} className={cn("h-9 w-12 rounded-lg border text-sm font-semibold transition-colors", on ? "border-primary bg-primary text-primary-foreground" : "border-border bg-card text-muted-foreground")}>{d}</button>;
              })}
            </div>
          </div>
          <div className="grid grid-cols-2 gap-4 md:max-w-md">
            <Field label="Start" htmlFor="set-start"><input id="set-start" type="time" className="fp-input" value={v.start || ""} onChange={(e) => set({ start: e.target.value })} data-testid="settings-start-input" /></Field>
            <Field label="End" htmlFor="set-end"><input id="set-end" type="time" className="fp-input" value={v.end || ""} onChange={(e) => set({ end: e.target.value })} data-testid="settings-end-input" /></Field>
          </div>
          {nums(["interval_s", "min_distance_m", "inactivity_min", "low_accuracy_m", "no_signal_extra_min", "outside_work_area_min", "poor_accuracy_min", "missed_visit_grace_min"], v, set)}
        </>
      )} />;
    if (sec === "radius") return <SettingsSection key="r" title="GPS radius" testId="settings-radius" s={s} editable={editable} keys={["geofence_radius_m"]} render={(v, set) => nums(["geofence_radius_m"], v, set)} />;
    if (sec === "routes")
      return <SettingsSection key="p" title="Route preferences" testId="settings-routes" s={s} editable={editable} keys={["default_plan_mode", "default_travel_mode", "auto_carry_forward", "plans_require_approval", "follow_up_reminder_min"]} render={(v, set) => (
        <>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <Field label="Default optimisation mode" htmlFor="set-mode"><Select id="set-mode" data-testid="settings-default-plan-mode" value={v.default_plan_mode} onChange={(x) => set({ default_plan_mode: x })} options={[["shortest", "Shortest"], ["fastest", "Fastest"], ["balanced", "Balanced"]]} /></Field>
            <Field label="Default travel mode" htmlFor="set-travel"><Select id="set-travel" data-testid="settings-default-travel-mode" value={v.default_travel_mode} onChange={(x) => set({ default_travel_mode: x })} options={[["car", "Car"], ["two_wheeler", "Two-wheeler"]]} /></Field>
          </div>
          <Toggle id="settings-auto-carry-forward" label="Carry forward unfinished visits" hint="Unfinished visits move to the next working day" checked={v.auto_carry_forward} onChange={(x) => set({ auto_carry_forward: x })} />
          <Toggle id="settings-plans-require-approval" label="Plans need supervisor approval" checked={v.plans_require_approval} onChange={(x) => set({ plans_require_approval: x })} />
          {nums(["follow_up_reminder_min"], v, set)}
        </>
      )} />;
    if (sec === "alerts")
      return <SettingsSection key="al" title="Alerts & summaries" testId="settings-alerts" s={s} editable={editable} keys={["missed_checkin_min", "late_tolerance_min", "report_threshold_min", "escalation_employee_min", "escalation_supervisor_min", "unproductive_min_visits", "unproductive_idle_min", "daily_summary_offset_min", "briefing_offset_min", "weekly_summary_time", "email_summaries"]} render={(v, set) => (
        <>
          <p className="text-[11px] font-bold uppercase tracking-wider text-muted-foreground">Alert thresholds</p>
          {nums(["missed_checkin_min", "late_tolerance_min", "report_threshold_min"], v, set)}
          <p className="text-[11px] font-bold uppercase tracking-wider text-muted-foreground">Escalation windows</p>
          {nums(["escalation_employee_min", "escalation_supervisor_min"], v, set)}
          <p className="text-[11px] font-bold uppercase tracking-wider text-muted-foreground">Unproductive schedule</p>
          {nums(["unproductive_min_visits", "unproductive_idle_min"], v, set)}
          <p className="text-[11px] font-bold uppercase tracking-wider text-muted-foreground">Summary send times</p>
          {nums(["daily_summary_offset_min", "briefing_offset_min"], v, set)}
          <Field label="Weekly management summary (Monday)" htmlFor="set-weekly-time">
            <input id="set-weekly-time" type="time" className="fp-input max-w-[200px]" value={v.weekly_summary_time || ""} onChange={(e) => set({ weekly_summary_time: e.target.value })} data-testid="settings-weekly_summary_time-input" />
          </Field>
          <Toggle id="settings-email-summaries" label="Email summaries on/off" hint="Daily, team and weekly summaries are also emailed where users allow it" checked={v.email_summaries} onChange={(x) => set({ email_summaries: x })} />
        </>
      )} />;
    if (sec === "ai")
      return <SettingsSection key="a" title="AI features" testId="settings-ai" s={s} editable keys={["ai_features", "ask_ai_rate_per_hour"]} render={(v, set) => (
        <>
          <p className="text-sm text-muted-foreground">Turning a feature off hides it on web and mobile, and the API rejects it. The deterministic engine keeps working.</p>
          {AI.map(([k, l]) => <Toggle key={k} id={`settings-ai-${k}`} label={l} checked={v.ai_features?.[k]} onChange={(x) => set({ ai_features: { ...v.ai_features, [k]: x } })} />)}
          {nums(["ask_ai_rate_per_hour"], v, set)}
        </>
      )} />;
    if (sec === "retention") return <Retention s={s} />;
    return null;
  };

  return (
    <div data-testid="settings-page">
      <PageHeader title="Settings" subtitle={session.company.name} />
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[220px_1fr]">
        <nav className="flex flex-row flex-wrap gap-1 lg:flex-col" aria-label="Settings sections" data-testid="settings-nav">
          {sections.map(([k, l]) => (
            <button key={k} onClick={() => f.set({ section: k })} aria-current={sec === k ? "page" : undefined} data-testid={`settings-nav-${k}`}
              className={cn("rounded-lg px-3 py-2 text-left text-sm font-semibold transition-colors", sec === k ? "bg-card text-foreground shadow-sm ring-1 ring-border" : "text-muted-foreground hover:bg-muted hover:text-foreground")}>{l}</button>
          ))}
        </nav>
        <div className="max-w-3xl">{body()}</div>
      </div>
    </div>
  );
}
