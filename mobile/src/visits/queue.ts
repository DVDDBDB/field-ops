// Offline queue for visit actions (arrive / depart / report) and file uploads.
// Time-ordered, each item carries a client id the server uses to de-duplicate, so retries are safe.
import { useEffect, useSyncExternalStore } from "react";
import { AppState, Platform } from "react-native";

import { API_BASE, api, ApiError, getApiToken } from "@/src/api";
import { queryClient } from "@/src/query-client";
import { storage } from "@/src/utils/storage";
import { uploadForm } from "@/src/utils/upload";

const KEY = "visit_queue_v1";

export type QueuedFile = {
  uri: string;
  name: string;
  mimeType: string;
  kind: "photo" | "document" | "voice";
  ownerType: "meeting" | "customer";
  ownerId: string;
  duration_s?: number;
  size?: number;
};

export type QItem = {
  id: string;
  kind: "arrive" | "depart" | "report" | "file";
  meetingId: string;
  body?: Record<string, unknown>;
  file?: QueuedFile;
  at: string;
};

let items: QItem[] = [];
let loaded = false;
let flushing = false;
let lastError: string | null = null;
const listeners = new Set<() => void>();
let snapshot: { items: QItem[]; lastError: string | null } = { items, lastError };

function emit() {
  snapshot = { items: [...items], lastError };
  listeners.forEach((l) => l());
}

async function load() {
  if (loaded) return;
  const raw = await storage.getItem(KEY, "[]" as string);
  try {
    items = typeof raw === "string" ? JSON.parse(raw) : Array.isArray(raw) ? (raw as QItem[]) : [];
  } catch {
    items = [];
  }
  loaded = true;
  emit();
}

async function save() {
  await storage.setItem(KEY, JSON.stringify(items));
  emit();
}

export const newClientId = () => `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;

async function persistLocalFile(f: QueuedFile): Promise<QueuedFile> {
  if (Platform.OS === "web") return f; // blob: URL lives for this browser session
  try {
    const { File, Paths } = await import("expo-file-system");
    const dest = new File(Paths.document, `queued-${newClientId()}-${f.name.replace(/[^A-Za-z0-9._-]/g, "_")}`);
    (new File(f.uri) as any).copy(dest);
    return { ...f, uri: dest.uri };
  } catch {
    return f;
  }
}

async function send(item: QItem, queued: boolean) {
  if (item.kind === "file") {
    const f = item.file!;
    const fields: Record<string, string> = { kind: f.kind, owner_type: f.ownerType, owner_id: f.ownerId, client_id: item.id, queued: String(queued) };
    if (f.duration_s != null) fields.duration_s = String(f.duration_s);
    let res: Response;
    try {
      res = await uploadForm(`${API_BASE}/files`, {
        fields,
        files: { file: { uri: f.uri, name: f.name, mimeType: f.mimeType } },
        headers: getApiToken() ? { Authorization: `Bearer ${getApiToken()}` } : undefined,
      });
    } catch {
      throw new ApiError("Can't reach the server. Check your connection and try again.", 0);
    }
    if (!res.ok) {
      const data = await res.json().catch(() => null);
      throw new ApiError(typeof data?.detail === "string" ? data.detail : "Upload failed. Try again.", res.status);
    }
    return res.json();
  }
  const path = { arrive: "arrive", depart: "depart", report: "report" }[item.kind];
  return api(`/meetings/${item.meetingId}/${path}`, { method: "POST", body: { ...item.body, at: item.at, client_id: item.id, queued } });
}

/** Put the server's answer into every cached copy of the meeting so cards update immediately. */
function applyResult(item: QItem, res: unknown) {
  const m = res as { id?: string } | null;
  if (item.kind !== "file" && m?.id) {
    queryClient.setQueryData(["meeting", m.id], res);
    queryClient.setQueriesData<{ items?: { id: string }[] }>({ queryKey: ["meetings"] }, (old) =>
      old?.items ? { ...old, items: old.items.map((x) => (x.id === m.id ? { ...x, ...(res as object) } : x)) } : old,
    );
  }
  if (item.meetingId) queryClient.invalidateQueries({ queryKey: ["meeting", item.meetingId] });
  queryClient.invalidateQueries({ queryKey: ["meetings"] });
  queryClient.invalidateQueries({ queryKey: ["customer"] });
}

const retryable = (e: unknown) => e instanceof ApiError && (e.status === 0 || e.status === 401 || e.status === 408 || e.status === 429 || e.status >= 500);

export async function flushVisits(): Promise<void> {
  await load();
  if (flushing || !items.length) return;
  flushing = true;
  try {
    while (items.length) {
      const item = items[0];
      try {
        applyResult(item, await send(item, true));
        lastError = null;
      } catch (e) {
        if (retryable(e)) break; // keep everything queued, in order
        lastError = `${e instanceof Error ? e.message : "Sync failed"} (${item.kind === "file" ? item.file?.name : item.kind})`;
      }
      items = items.slice(1);
      await save();
      if (item.meetingId) queryClient.invalidateQueries({ queryKey: ["meeting", item.meetingId] });
    }
  } finally {
    flushing = false;
    queryClient.invalidateQueries({ queryKey: ["meetings"] });
    emit();
  }
}

/**
 * Try the action online; if the device is offline (or the queue already has items, to keep order)
 * save it on the device and sync later. `offlineCheck` re-applies server rules locally before queueing.
 */
export async function runVisitAction(
  input: Omit<QItem, "id" | "at"> & { offlineCheck?: () => void },
): Promise<"sent" | "queued"> {
  await load();
  const { offlineCheck, ...rest } = input;
  let item: QItem = { ...rest, id: newClientId(), at: new Date().toISOString() };
  const enqueue = async () => {
    offlineCheck?.();
    if (item.file) item = { ...item, file: await persistLocalFile(item.file) };
    items = [...items, item];
    await save();
    flushVisits();
    return "queued" as const;
  };
  if (items.length) return enqueue();
  try {
    applyResult(item, await send(item, false));
    return "sent";
  } catch (e) {
    if (e instanceof ApiError && (e.status === 0 || e.status >= 500)) return enqueue();
    throw e;
  }
}

export function useVisitQueue() {
  const snap = useSyncExternalStore(
    (cb) => {
      listeners.add(cb);
      return () => listeners.delete(cb);
    },
    () => snapshot,
    () => snapshot,
  );
  useEffect(() => {
    load().then(flushVisits);
    const t = setInterval(flushVisits, 15000);
    const sub = AppState.addEventListener("change", (s) => s === "active" && flushVisits());
    const online = () => flushVisits();
    if (Platform.OS === "web" && typeof window !== "undefined") window.addEventListener("online", online);
    return () => {
      clearInterval(t);
      sub.remove();
      if (Platform.OS === "web" && typeof window !== "undefined") window.removeEventListener("online", online);
    };
  }, []);
  return snap;
}

/** Status the UI should show while actions for this meeting are still waiting to sync. */
export function pendingStatus(meetingId: string, queue: QItem[]): "in_progress" | "report_pending" | "completed" | null {
  const kinds = queue.filter((q) => q.meetingId === meetingId && q.kind !== "file").map((q) => q.kind);
  if (kinds.includes("report")) return "completed";
  if (kinds.includes("depart")) return "report_pending";
  if (kinds.includes("arrive")) return "in_progress";
  return null;
}
