import { createContext, useCallback, useContext, useEffect, useRef } from "react";
import { getToken, WS_URL } from "@/lib/api";
import { useAuth } from "@/lib/auth";

const SocketContext = createContext(() => () => {});

/** One WebSocket per signed-in tab: team positions + notifications. Reconnects with backoff. */
export function SocketProvider({ children }) {
  const { status } = useAuth();
  const listeners = useRef(new Set());

  useEffect(() => {
    if (status !== "signedIn") return;
    let ws = null;
    let closed = false;
    let retry;
    let ping;
    const connect = (delay = 1000) => {
      const token = getToken();
      if (!token) return;
      ws = new WebSocket(`${WS_URL}?token=${encodeURIComponent(token)}`);
      ws.onopen = () => {
        ws.send(JSON.stringify({ type: "subscribe", scope: "team" }));
        ping = setInterval(() => ws?.readyState === 1 && ws.send(JSON.stringify({ type: "ping" })), 25000);
      };
      ws.onmessage = (e) => {
        try {
          const m = JSON.parse(String(e.data));
          listeners.current.forEach((l) => l(m));
        } catch {
          /* ignore */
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
  }, [status]);

  const subscribe = useCallback((fn) => {
    listeners.current.add(fn);
    return () => listeners.current.delete(fn);
  }, []);

  return <SocketContext.Provider value={subscribe}>{children}</SocketContext.Provider>;
}

export function useSocket(cb) {
  const subscribe = useContext(SocketContext);
  const ref = useRef(cb);
  ref.current = cb;
  useEffect(() => subscribe((m) => ref.current(m)), [subscribe]);
}
