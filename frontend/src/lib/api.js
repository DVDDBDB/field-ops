// Single API client — same endpoints as the mobile app (/app/mobile/src/api.ts), plus X-Client: web.
const BACKEND = process.env.REACT_APP_BACKEND_URL;
export const API_BASE = `${BACKEND}/api`;
export const WS_URL = `${String(BACKEND).replace(/^http/, "ws")}/api/ws`;
export const absUrl = (p) => (!p ? p : /^https?:/.test(p) ? p : `${BACKEND}${p}`);

const TOKEN_KEY = "fp_token";
let token = localStorage.getItem(TOKEN_KEY);
let onUnauthorized = null;

export function setToken(t) {
  token = t;
  if (t) localStorage.setItem(TOKEN_KEY, t);
  else localStorage.removeItem(TOKEN_KEY);
}
export const getToken = () => token;
export const setUnauthorizedHandler = (fn) => (onUnauthorized = fn);

export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

function formatDetail(detail) {
  if (detail == null) return "Something went wrong. Please try again.";
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) return detail.map((e) => e?.msg ?? String(e)).join(" ");
  if (typeof detail?.msg === "string") return detail.msg;
  if (typeof detail?.message === "string") return detail.message;
  return String(detail);
}

function headers(json) {
  return {
    "X-Client": "web",
    ...(json ? { "Content-Type": "application/json" } : {}),
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  };
}

async function raw(path, { method = "GET", body, form } = {}) {
  try {
    return await fetch(`${API_BASE}${path}`, {
      method,
      headers: headers(body !== undefined),
      body: form ?? (body !== undefined ? JSON.stringify(body) : undefined),
    });
  } catch {
    throw new ApiError("Can't reach the server. Check your connection and try again.", 0);
  }
}

async function fail(res, path) {
  const data = await res.json().catch(() => null);
  if (res.status === 401 && token && !path.startsWith("/auth/login")) onUnauthorized?.();
  throw new ApiError(formatDetail(data?.detail), res.status);
}

export async function api(path, opts = {}) {
  const res = await raw(path, opts);
  if (!res.ok) await fail(res, path);
  return res.json().catch(() => null);
}

/** Authenticated file download (reports, templates, audit export). */
export async function download(path, fallbackName = "download") {
  const res = await raw(path);
  if (!res.ok) await fail(res, path);
  const blob = await res.blob();
  const cd = res.headers.get("content-disposition") || "";
  const name = cd.match(/filename="?([^";]+)"?/)?.[1] || fallbackName;
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
  return name;
}

export function qs(obj) {
  const p = new URLSearchParams();
  Object.entries(obj).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== "") p.set(k, v);
  });
  return p.toString();
}

/** Authenticated object URL for a stored file id (receipts, form photos/signatures). */
const blobCache = new Map();
export async function fileObjectUrl(fileId) {
  if (blobCache.has(fileId)) return blobCache.get(fileId);
  const res = await raw(`/files/${fileId}/content`);
  if (!res.ok) await fail(res, "/files");
  const url = URL.createObjectURL(await res.blob());
  blobCache.set(fileId, url);
  return url;
}
