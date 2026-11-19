import * as Battery from "expo-battery";
import * as Location from "expo-location";
import { createContext, ReactNode, useCallback, useContext, useEffect, useState } from "react";
import { Platform } from "react-native";

import { api } from "@/src/api";
import { useAuth } from "@/src/auth";
import { backgroundActive, canTrackInBackground, clearQueue, onQueueChange, queueSize, startTracking, stopTracking } from "@/src/tracking/engine";

export const promptSeenKey = (uid: string) => `consent_prompt_seen_${uid}`;
export const LOCATION_OFF = "Location is off. Turn it on to check in.";

export type Fix = { at: string; time: string; lat: number | null; lng: number | null; accuracy: number | null; place: string | null; low_accuracy_label: string | null; reason?: string | null };
export type MyDay = {
  attendance: null | { id: string; date: string; status: "checked_in" | "checked_out"; check_in: Fix; check_out: Fix | null; working_minutes: number; working_hours_label: string };
  consent: null | { version: string; agreed_at: string };
  in_working_hours: boolean;
  tracking_active: boolean;
  message: string | null;
  paused_message: string | null;
  distance_km: number;
  settings: { interval_s: number; min_distance_m: number; low_accuracy_m: number; working_days: number[]; start: string; end: string };
};

export class LocationError extends Error {
  canAskAgain: boolean;
  constructor(canAskAgain: boolean) {
    super(LOCATION_OFF);
    this.canAskAgain = canAskAgain;
  }
}

type Value = {
  day: MyDay | null;
  pending: number;
  background: boolean;
  backgroundSupported: boolean;
  reload: () => Promise<void>;
  giveConsent: () => Promise<void>;
  withdrawConsent: () => Promise<void>;
  checkIn: () => Promise<void>;
  checkOut: () => Promise<void>;
};

const Ctx = createContext<Value | null>(null);

export async function currentFix(): Promise<Location.LocationObject> {
  if (Platform.OS !== "web" && !(await Location.hasServicesEnabledAsync())) throw new LocationError(true);
  let perm = await Location.getForegroundPermissionsAsync();
  if (!perm.granted && perm.canAskAgain) perm = await Location.requestForegroundPermissionsAsync();
  if (!perm.granted) throw new LocationError(perm.canAskAgain);
  try {
    return await Promise.race([
      Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.High }),
      new Promise<never>((_, rej) => setTimeout(() => rej(new Error("timeout")), 20000)),
    ]);
  } catch {
    throw new LocationError(true);
  }
}

async function battery() {
  try {
    const l = await Battery.getBatteryLevelAsync();
    return l >= 0 ? l : null;
  } catch {
    return null;
  }
}

export function TrackingProvider({ children }: { children: ReactNode }) {
  const { session } = useAuth();
  const isEmployee = session?.user.role === "field_employee";
  const [day, setDay] = useState<MyDay | null>(null);
  const [pending, setPending] = useState(0);
  const [background, setBackground] = useState(false);

  const reload = useCallback(async () => {
    try {
      setDay(await api<MyDay>("/attendance/me"));
    } catch {
      // offline: keep last known state; queued points still upload later
    }
  }, []);

  useEffect(() => {
    if (!isEmployee) return;
    reload();
    queueSize().then(setPending);
    let prev = 0;
    const off = onQueueChange((n) => {
      setPending(n);
      if (n === 0 && prev > 0) reload(); // refresh distance/status after an upload
      prev = n;
    });
    const t = setInterval(reload, 60000); // re-checks working hours every minute
    return () => {
      off();
      clearInterval(t);
    };
  }, [isEmployee, reload]);

  // Start/stop the GPS watcher from server truth: consent + checked in + inside working hours.
  const active = !!day?.tracking_active;
  const interval = day?.settings.interval_s ?? 60;
  const minDist = day?.settings.min_distance_m ?? 25;
  useEffect(() => {
    if (!isEmployee) return;
    if (active) {
      startTracking({ interval_s: interval, min_distance_m: minDist }).then(() => setBackground(backgroundActive())).catch(() => {});
    } else {
      stopTracking().then(() => setBackground(false));
    }
  }, [isEmployee, active, interval, minDist]);

  useEffect(() => {
    if (!session) stopTracking();
  }, [session]);

  const value: Value = {
    day,
    pending,
    background,
    backgroundSupported: canTrackInBackground,
    reload,
    giveConsent: async () => {
      await api("/consent", { method: "POST", body: {} });
      await reload();
    },
    withdrawConsent: async () => {
      await stopTracking();
      await clearQueue();
      await api("/consent/withdraw", { method: "POST" });
      await reload();
    },
    checkIn: async () => {
      const loc = await currentFix();
      const res = await api<MyDay>("/attendance/check-in", {
        method: "POST",
        body: {
          lat: loc.coords.latitude,
          lng: loc.coords.longitude,
          accuracy: loc.coords.accuracy,
          speed: loc.coords.speed != null && loc.coords.speed >= 0 ? loc.coords.speed : null,
          is_mock: !!(loc as any).mocked,
          battery: await battery(),
        },
      });
      setDay(res);
    },
    checkOut: async () => {
      let body: Record<string, unknown> = {};
      try {
        const loc = await currentFix();
        body = { lat: loc.coords.latitude, lng: loc.coords.longitude, accuracy: loc.coords.accuracy, is_mock: !!(loc as any).mocked, battery: await battery() };
      } catch {
        // checking out still works without a fix
      }
      await stopTracking();
      setDay(await api<MyDay>("/attendance/check-out", { method: "POST", body }));
    },
  };
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useTracking() {
  const v = useContext(Ctx);
  if (!v) throw new Error("useTracking outside TrackingProvider");
  return v;
}
