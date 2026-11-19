// Device location pipeline: real GPS fixes -> time-ordered offline queue -> idempotent batch upload.
// Never creates or interpolates positions; every queued point is a fix reported by the device.
import Constants, { ExecutionEnvironment } from "expo-constants";
import * as Battery from "expo-battery";
import * as Location from "expo-location";
import { Platform } from "react-native";

import { api, ApiError, getApiToken, setApiToken } from "@/src/api";
import { storage } from "@/src/utils/storage";

export const BG_TASK = "fieldpilot-background-location";
const QUEUE_KEY = "location_queue_v1";

export type QueuedPoint = {
  client_point_id: string;
  lat: number;
  lng: number;
  accuracy: number | null;
  speed: number | null;
  heading: number | null;
  battery: number | null;
  is_mock: boolean;
  recorded_at: string;
  source: "foreground" | "background";
};

/** Background tracking only exists in installable builds (not Expo Go, not web). */
export const canTrackInBackground = Platform.OS !== "web" && Constants.executionEnvironment !== ExecutionEnvironment.StoreClient;

let queue: QueuedPoint[] | null = null;
let flushing = false;
const listeners = new Set<(n: number) => void>();

export function onQueueChange(fn: (n: number) => void) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

async function load(): Promise<QueuedPoint[]> {
  if (!queue) {
    const raw = await storage.getItem(QUEUE_KEY, "[]" as string);
    try {
      queue = typeof raw === "string" ? JSON.parse(raw) : Array.isArray(raw) ? (raw as QueuedPoint[]) : [];
    } catch {
      queue = [];
    }
  }
  return queue!;
}

async function save() {
  await storage.setItem(QUEUE_KEY, JSON.stringify(queue ?? []));
  listeners.forEach((l) => l(queue?.length ?? 0));
}

async function batteryLevel(): Promise<number | null> {
  try {
    const level = await Battery.getBatteryLevelAsync();
    return level >= 0 ? Math.round(level * 100) / 100 : null;
  } catch {
    return null;
  }
}

export async function enqueue(loc: Location.LocationObject, source: QueuedPoint["source"]) {
  const q = await load();
  const point: QueuedPoint = {
    client_point_id: `${loc.timestamp}-${Math.random().toString(36).slice(2, 10)}`,
    lat: loc.coords.latitude,
    lng: loc.coords.longitude,
    accuracy: loc.coords.accuracy ?? null,
    speed: loc.coords.speed != null && loc.coords.speed >= 0 ? loc.coords.speed : null,
    heading: loc.coords.heading ?? null,
    battery: await batteryLevel(),
    is_mock: !!(loc as any).mocked,
    recorded_at: new Date(loc.timestamp).toISOString(),
    source,
  };
  q.push(point);
  q.sort((a, b) => a.recorded_at.localeCompare(b.recorded_at));
  await save();
}

export async function queueSize() {
  return (await load()).length;
}

/** Upload queued points oldest-first. Server de-duplicates by client_point_id, so retries are safe. */
export async function flush(): Promise<void> {
  if (flushing) return;
  flushing = true;
  try {
    if (!getApiToken()) {
      const saved = await storage.secureGet("auth_token", null);
      if (typeof saved === "string") setApiToken(saved);
    }
    const q = await load();
    while (q.length) {
      const batch = q.slice(0, 100);
      await api("/tracking/points", { method: "POST", body: { points: batch } });
      const sent = new Set(batch.map((p) => p.client_point_id));
      queue = q.filter((p) => !sent.has(p.client_point_id));
      q.splice(0, q.length, ...queue);
      await save();
    }
  } catch (e) {
    // Offline (0), auth (401), timeouts/rate limits and server errors (5xx) keep the queue for retry.
    // Only a permanent client error (other 4xx) means the server will never accept this batch.
    if (e instanceof ApiError && e.status >= 400 && e.status < 500 && ![401, 403, 408, 429].includes(e.status)) {
      await clearQueue();
    }
  } finally {
    flushing = false;
  }
}

export async function clearQueue() {
  queue = [];
  await save();
}

// ---------------- Foreground watcher with adaptive heartbeat ----------------
type Settings = { interval_s: number; min_distance_m: number };
let sub: Location.LocationSubscription | null = null;
let timers: ReturnType<typeof setInterval>[] = [];
let last: { lat: number; lng: number; t: number } | null = null;
let stationary = false;
let bgStarted = false;

function metres(a: { lat: number; lng: number }, b: { lat: number; lng: number }) {
  const R = 6371008.8;
  const toR = (x: number) => (x * Math.PI) / 180;
  const dp = toR(b.lat - a.lat);
  const dl = toR(b.lng - a.lng);
  const h = Math.sin(dp / 2) ** 2 + Math.cos(toR(a.lat)) * Math.cos(toR(b.lat)) * Math.sin(dl / 2) ** 2;
  return 2 * R * Math.asin(Math.sqrt(h));
}

async function handle(loc: Location.LocationObject, s: Settings, heartbeat: boolean) {
  const p = { lat: loc.coords.latitude, lng: loc.coords.longitude, t: loc.timestamp };
  const dist = last ? metres(last, p) : Infinity;
  if (!last || dist >= s.min_distance_m || heartbeat) {
    stationary = last !== null && dist < s.min_distance_m;
    last = p;
    await enqueue(loc, "foreground");
    flush();
  }
}

export function isTracking() {
  return sub !== null;
}

export async function startTracking(s: Settings) {
  if (sub) return;
  last = null;
  sub = await Location.watchPositionAsync(
    { accuracy: Location.Accuracy.High, timeInterval: s.interval_s * 1000, distanceInterval: s.min_distance_m },
    (loc) => handle(loc, s, false),
  );
  // Heartbeat: real fix every interval while moving, every 3x interval when stationary (battery saver).
  timers.push(
    setInterval(async () => {
      const wait = s.interval_s * 1000 * (stationary ? 3 : 1);
      if (last && Date.now() - last.t < wait) return;
      try {
        const loc = await Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.Balanced });
        await handle(loc, s, true);
      } catch {
        // no fix available: send nothing (never invent a position)
      }
    }, Math.max(5000, (s.interval_s * 1000) / 2)),
  );
  timers.push(setInterval(() => flush(), 15000));
  flush();
  if (canTrackInBackground) {
    try {
      const bg = await Location.getBackgroundPermissionsAsync();
      const granted = bg.granted || (bg.canAskAgain && (await Location.requestBackgroundPermissionsAsync()).granted);
      if (granted) {
        await Location.startLocationUpdatesAsync(BG_TASK, {
          accuracy: Location.Accuracy.Balanced,
          timeInterval: s.interval_s * 1000,
          distanceInterval: s.min_distance_m,
          deferredUpdatesInterval: s.interval_s * 1000,
          pausesUpdatesAutomatically: true,
          activityType: Location.ActivityType.OtherNavigation,
          showsBackgroundLocationIndicator: true,
          foregroundService: {
            notificationTitle: "FieldPilot is tracking your work route",
            notificationBody: "Shared with your managers until you check out.",
          },
        });
        bgStarted = true;
      }
    } catch {
      bgStarted = false; // foreground tracking continues
    }
  }
}

export function backgroundActive() {
  return bgStarted;
}

export async function stopTracking() {
  sub?.remove();
  sub = null;
  timers.forEach(clearInterval);
  timers = [];
  last = null;
  if (bgStarted || canTrackInBackground) {
    try {
      if (await Location.hasStartedLocationUpdatesAsync(BG_TASK)) await Location.stopLocationUpdatesAsync(BG_TASK);
    } catch {
      // not started
    }
    bgStarted = false;
  }
  await flush();
}
