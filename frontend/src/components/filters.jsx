import { X } from "lucide-react";
import { Select, Segmented } from "@/components/common";
import { DateRangeInputs } from "@/components/DateInput";
import { useBranches, useDepartments, useEmployees, useRegions, useSupervisors } from "@/lib/hooks";
import { PRIORITIES, RANGE_OPTIONS } from "@/lib/fmt";
import { useFocus } from "@/lib/focus";
import { useSession } from "@/lib/auth";

export function RangeControl({ f, labels, testId = "range" }) {
  const range = f.get("range");
  const opts = labels ? RANGE_OPTIONS.map(([k, l]) => [k, labels[k] || l]) : RANGE_OPTIONS;
  return (
    <div className="flex flex-wrap items-center gap-2">
      <Segmented value={range} onChange={(v) => f.set({ range: v })} options={opts} testId={testId} />
      {range === "custom" ? (
        <DateRangeInputs from={f.get("from")} to={f.get("to")} onChange={f.set} idPrefix={testId} fromTestId={`${testId}-from-input`} toTestId={`${testId}-to-input`} />
      ) : null}
    </div>
  );
}

const items = (q, map = (u) => [u.id, u.name]) => (q.data?.items || []).map(map);

function FilterSelect({ id, label, value, onChange, options }) {
  return (
    <div className="flex min-w-[150px] flex-col">
      <label htmlFor={id} className="sr-only">
        {label}
      </label>
      <Select id={id} data-testid={id} value={value} onChange={onChange} options={options} placeholder={`All ${label.toLowerCase()}`} className="h-9" />
    </div>
  );
}

/** Filter row for the scope filters the backend supports. `show` lists which to render. */
export function ScopeFilters({ f, show = ["supervisor", "employee", "region", "branch", "department"], prefix = "filter" }) {
  const s = useSession();
  const emps = useEmployees();
  const sups = useSupervisors();
  const regions = useRegions();
  const branches = useBranches();
  const deps = useDepartments();
  const isSupervisor = s?.user?.role === "supervisor";
  const map = {
    supervisor: !isSupervisor && ["supervisor_id", "Supervisors", items(sups)],
    employee: ["employee_id", "Employees", items(emps)],
    region: ["region_id", "Regions", items(regions)],
    branch: ["branch_id", "Branches", items(branches)],
    department: ["department_id", "Departments", items(deps)],
    priority: ["priority", "Priorities", PRIORITIES],
  };
  return show.map((k) => {
    const cfg = map[k];
    if (!cfg) return null;
    const [key, label, options] = cfg;
    return <FilterSelect key={k} id={`${prefix}-${k}-select`} label={label} value={f.get(key)} onChange={(v) => f.set({ [key]: v })} options={options} />;
  });
}

export function FocusNotice() {
  const { focus, setFocus } = useFocus();
  if (!focus) return null;
  return (
    <span data-testid="focus-notice" className="chip tone-info chip-plain">
      Team of {focus.name}
      <button aria-label="Clear focus" onClick={() => setFocus(null)} className="rounded-full hover:opacity-70" data-testid="focus-notice-clear">
        <X className="h-3 w-3" />
      </button>
    </span>
  );
}

export function FilterBar({ children }) {
  return <div className="flex flex-wrap items-center gap-2 rounded-xl border border-border bg-card p-2.5 shadow-sm">{children}</div>;
}
