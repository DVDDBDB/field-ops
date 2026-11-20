// Single API client. Bearer token lives in memory here; AuthProvider persists it.
const BASE = `${process.env.EXPO_PUBLIC_BACKEND_URL}/api`;

let token: string | null = null;
let onUnauthorized: (() => void) | null = null;

export const API_BASE = BASE;
/** Absolute URL for a backend-relative path such as a signed file link ("/api/files/..."). */
export const absUrl = (path: string) => `${process.env.EXPO_PUBLIC_BACKEND_URL}${path}`;

export function setApiToken(t: string | null) {
  token = t;
}

export function getApiToken() {
  return token;
}

export const WS_URL = `${String(process.env.EXPO_PUBLIC_BACKEND_URL).replace(/^http/, "ws")}/api/ws`;

export function setUnauthorizedHandler(fn: (() => void) | null) {
  onUnauthorized = fn;
}

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

function formatDetail(detail: unknown): string {
  if (detail == null) return "Something went wrong. Please try again.";
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) return detail.map((e: any) => e?.msg ?? String(e)).join(" ");
  if (typeof (detail as any)?.msg === "string") return (detail as any).msg;
  return String(detail);
}

export async function api<T = any>(path: string, opts: { method?: string; body?: unknown } = {}): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${BASE}${path}`, {
      method: opts.method ?? "GET",
      headers: {
        "Content-Type": "application/json",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
    });
  } catch {
    throw new ApiError("Can't reach the server. Check your connection and try again.", 0);
  }
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    if (res.status === 401 && token && !path.startsWith("/auth/login")) onUnauthorized?.();
    throw new ApiError(formatDetail(data?.detail), res.status);
  }
  return data as T;
}

// ---- Shared types ----
export type Role = "super_admin" | "admin" | "regional_manager" | "supervisor" | "field_employee";

export const ROLE_LABELS: Record<Role, string> = {
  super_admin: "Super Admin",
  admin: "Admin",
  regional_manager: "Regional Manager",
  supervisor: "Supervisor",
  field_employee: "Field Employee",
};

export type PersonSummary = { id: string; name: string; role: Role; role_label: string; status: string };

export type Person = {
  id: string;
  travel_mode?: "two_wheeler" | "car";
  name: string;
  email: string;
  phone: string | null;
  employee_code: string | null;
  role: Role;
  role_label: string;
  status: "active" | "inactive";
  is_demo: boolean;
  theme?: "system" | "light" | "dark";
  region_ids: string[];
  regions: { id: string; name: string }[];
  manager_id: string | null;
  manager: PersonSummary | null;
  additional_supervisor_ids: string[];
  additional_supervisors: PersonSummary[];
  relation?: "primary" | "additional";
  team_count?: number;
  can?: {
    edit: boolean;
    change_role: boolean;
    reassign: boolean;
    deactivate: boolean;
    reactivate: boolean;
    reset_password: boolean;
  };
};

export type Company = {
  id: string;
  name: string;
  timezone: string;
  currency: string;
  country: string;
  phone_prefix: string;
  distance_unit: string;
  is_demo: boolean;
  ai_features?: Partial<Record<string, boolean>>;
  location_retention_days?: number;
};

export type Capabilities = {
  view_people: boolean;
  view_org: boolean;
  add_user: boolean;
  creatable_roles: Role[];
  edit_team_profiles: boolean;
  reassign: boolean;
  manage_permissions: boolean;
  view_audit: boolean;
  edit_company: boolean;
  manage_regions: boolean;
};

export type SessionPayload = {
  user: Person;
  company: Company;
  capabilities: Capabilities;
  must_change_password: boolean;
};

export type RegionStat = {
  id: string;
  name: string;
  description: string;
  supervisor_count: number;
  employee_count: number;
  regional_managers: { id: string; name: string }[];
};
