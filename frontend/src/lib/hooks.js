import { useCallback, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { useFocus } from "@/lib/focus";
import { queryClient } from "@/lib/query";
import { useSession } from "@/lib/auth";
import { todayIn } from "@/lib/fmt";

export function useApi(path, opts = {}) {
  return useQuery({ queryKey: [path], queryFn: () => api(path), enabled: !!path && (opts.enabled ?? true), ...opts });
}

export const useEmployees = () => useApi("/users?role=field_employee&status=active&limit=500");
export const useSupervisors = () => useApi("/users?role=supervisor&status=active&limit=500");
export const useRegions = () => useApi("/regions");
export const useBranches = () => useApi("/org/branches");
export const useDepartments = () => useApi("/org/departments");

export function useToday() {
  const s = useSession();
  return todayIn(s?.company?.timezone || "Asia/Kolkata");
}

/** URL-backed filters, so KPI clicks and reloads land on the same filtered list. */
export function useFilters(defaults = {}) {
  const [sp, setSp] = useSearchParams();
  const get = useCallback((k) => sp.get(k) ?? defaults[k] ?? "", [sp, defaults]);
  const set = useCallback(
    (patch) => {
      // Read the live URL, not the render-time params: two quick updates (e.g. custom "from" then "to")
      // would otherwise both start from the same stale params and the second would drop the first.
      setSp(
        () => {
          const n = new URLSearchParams(window.location.search);
          Object.entries(patch).forEach(([k, v]) => (v === "" || v == null ? n.delete(k) : n.set(k, v)));
          return n;
        },
        { replace: true },
      );
    },
    [setSp],
  );
  return { get, set, sp };
}

/** Effective supervisor filter = explicit filter, else the header Focus. */
export function useSupervisorScope(explicit) {
  const { focus } = useFocus();
  return explicit || focus?.id || "";
}

/** Common scope params for /web/* and /reports/* endpoints. */
export function useScopeParams(f, keys = ["employee_id", "branch_id", "department_id", "region_id"]) {
  const sup = useSupervisorScope(f.get("supervisor_id"));
  const out = { supervisor_id: sup };
  keys.forEach((k) => (out[k] = f.get(k)));
  return out;
}

/** Client-side team filter for endpoints without a supervisor param (live map, schedule, exceptions). */
export function useTeamFilter(supervisorId) {
  const emps = useEmployees();
  return useMemo(() => {
    if (!supervisorId) return null;
    const ids = new Set(
      (emps.data?.items || [])
        .filter((u) => u.manager_id === supervisorId || (u.additional_supervisor_ids || []).includes(supervisorId))
        .map((u) => u.id),
    );
    return (uid) => ids.has(uid);
  }, [emps.data, supervisorId]);
}

/** Run a mutation with toast + refetch everything. */
export function useRun() {
  const [busy, setBusy] = useState(null);
  const run = useCallback(async (key, fn, success) => {
    setBusy(key);
    try {
      const r = await fn();
      if (success) toast.success(typeof success === "function" ? success(r) : success);
      await queryClient.invalidateQueries();
      return r;
    } catch (e) {
      toast.error(e.message);
      throw e;
    } finally {
      setBusy(null);
    }
  }, []);
  return { busy, run };
}
