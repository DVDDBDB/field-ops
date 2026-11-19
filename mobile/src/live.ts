import { useEffect, useRef } from "react";

import { getApiToken, WS_URL } from "@/src/api";
import { ThemeColors } from "@/src/theme";

export type LiveMarker = {
  user: { id: string; name: string; employee_code: string | null; region_ids: string[] };
  status: "moving" | "idle" | "no_signal" | "checked_out" | "not_checked_in";
  status_label: string;
  last_point: { lat: number; lng: number; accuracy: number | null; battery: number | null; recorded_at: string; time: string } | null;
  checked_in_at: string | null;
  checked_out_at: string | null;
  distance_km: number;
  risk: string[];
};

/** Live position stream (team scope). Reconnects with backoff; callers also poll as a fallback. */
export function useLiveSocket(onMarker: (m: LiveMarker) => void, enabled = true) {
  const cb = useRef(onMarker);
  cb.current = onMarker;
  useEffect(() => {
    if (!enabled) return;
    let ws: WebSocket | null = null;
    let closed = false;
    let retry: ReturnType<typeof setTimeout>;
    let ping: ReturnType<typeof setInterval>;
    const connect = (delay = 1000) => {
      const token = getApiToken();
      if (!token) return;
      ws = new WebSocket(`${WS_URL}?token=${encodeURIComponent(token)}`);
      ws.onopen = () => {
        ws?.send(JSON.stringify({ type: "subscribe", scope: "team" }));
        ping = setInterval(() => ws?.readyState === 1 && ws.send(JSON.stringify({ type: "ping" })), 25000);
      };
      ws.onmessage = (e) => {
        try {
          const m = JSON.parse(String(e.data));
          if (m.type === "position" && m.marker) cb.current(m.marker);
        } catch {
          // ignore
        }
      };
      ws.onclose = () => {
        clearInterval(ping);
        if (!closed) retry = setTimeout(() => connect(Math.min(delay * 2, 15000)), delay);
      };
    };
    connect();
    return () => {
      closed = true;
      clearTimeout(retry);
      clearInterval(ping);
      ws?.close();
    };
  }, [enabled]);
}

export function ago(iso: string | undefined | null, now: number): string {
  if (!iso) return "—";
  const mins = Math.max(0, Math.round((now - new Date(iso).getTime()) / 60000));
  if (mins < 1) return "just now";
  if (mins < 60) return `${mins} min ago`;
  const h = Math.floor(mins / 60);
  return `${h} h ${mins % 60} min ago`;
}

export function statusColor(c: ThemeColors, s: LiveMarker["status"]) {
  return s === "moving" ? c.success : s === "idle" ? c.warning : s === "no_signal" ? c.error : c.muted;
}
