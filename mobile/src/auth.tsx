import * as Linking from "expo-linking";
import * as WebBrowser from "expo-web-browser";
import { createContext, ReactNode, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { AppState, Platform } from "react-native";

import { api, ApiError, SessionPayload, setApiToken, setUnauthorizedHandler } from "@/src/api";
import { queryClient } from "@/src/query-client";
import { setThemePreference } from "@/src/theme";
import { storage } from "@/src/utils/storage";

const TOKEN_KEY = "auth_token";

type Status = "loading" | "signedOut" | "signedIn" | "offline";

type AuthValue = {
  status: Status;
  session: SessionPayload | null;
  authError: string | null;
  clearAuthError: () => void;
  login: (email: string, password: string) => Promise<void>;
  demoLogin: (role: string) => Promise<void>;
  register: (body: { company_name: string; name: string; email: string; password: string }) => Promise<void>;
  googleLogin: () => Promise<void>;
  changePassword: (newPassword: string, currentPassword?: string) => Promise<void>;
  refresh: () => Promise<void>;
  logout: () => Promise<void>;
  retry: () => void;
};

const AuthContext = createContext<AuthValue | null>(null);

function extractSessionId(url: string | null | undefined): string | null {
  if (!url) return null;
  const match = url.match(/[#?&]session_id=([^&#]+)/);
  return match ? decodeURIComponent(match[1]) : null;
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<Status>("loading");
  const [session, setSession] = useState<SessionPayload | null>(null);
  const [authError, setAuthError] = useState<string | null>(null);
  const processing = useRef(false);

  const signOutLocal = useCallback(async () => {
    setApiToken(null);
    await storage.secureRemove(TOKEN_KEY);
    queryClient.clear();
    setSession(null);
    setStatus("signedOut");
  }, []);

  const acceptLogin = useCallback(async (payload: SessionPayload & { token: string }) => {
    setApiToken(payload.token);
    await storage.secureSet(TOKEN_KEY, payload.token);
    queryClient.clear();
    const { token: _t, ...rest } = payload;
    setSession(rest);
    setAuthError(null);
    setStatus("signedIn");
  }, []);

  const exchangeGoogle = useCallback(
    async (sessionId: string) => {
      if (processing.current) return;
      processing.current = true;
      try {
        const payload = await api<SessionPayload & { token: string }>("/auth/google", {
          method: "POST",
          body: { session_id: sessionId },
        });
        await acceptLogin(payload);
      } catch (e) {
        setAuthError(e instanceof Error ? e.message : "Google sign-in failed");
        await signOutLocal();
      } finally {
        processing.current = false;
      }
    },
    [acceptLogin, signOutLocal],
  );

  // REQ-240: the theme saved on the server (shared with the web dashboard) wins after sign-in
  const serverTheme = session?.user.theme;
  useEffect(() => {
    if (serverTheme) setThemePreference(serverTheme);
  }, [serverTheme]);

  const restore = useCallback(async () => {
    setStatus("loading");
    // A returning Google redirect wins over any stored session.
    if (Platform.OS === "web" && typeof window !== "undefined") {
      const sid = extractSessionId(window.location.hash) ?? extractSessionId(window.location.search);
      if (sid) {
        window.history.replaceState(null, "", window.location.pathname);
        await exchangeGoogle(sid);
        return;
      }
    } else {
      const sid = extractSessionId(await Linking.getInitialURL());
      if (sid) {
        await exchangeGoogle(sid);
        return;
      }
    }
    const saved = await storage.secureGet(TOKEN_KEY, null);
    if (!saved || typeof saved !== "string") {
      setStatus("signedOut");
      return;
    }
    setApiToken(saved);
    try {
      setSession(await api<SessionPayload>("/auth/me"));
      setStatus("signedIn");
    } catch (e) {
      if (e instanceof ApiError && e.status === 0) setStatus("offline");
      else await signOutLocal();
    }
  }, [exchangeGoogle, signOutLocal]);

  useEffect(() => {
    setUnauthorizedHandler(() => {
      signOutLocal();
    });
    restore();
    const sub = Linking.addEventListener("url", ({ url }) => {
      const sid = extractSessionId(url);
      if (sid) exchangeGoogle(sid);
    });
    return () => {
      sub.remove();
      setUnauthorizedHandler(null);
    };
  }, [restore, exchangeGoogle, signOutLocal]);

  const refresh = useCallback(async () => {
    try {
      setSession(await api<SessionPayload>("/auth/me"));
    } catch {
      // 401 handled globally; network errors keep the current session
    }
  }, []);

  // Pick up permission changes when the app returns to the foreground.
  useEffect(() => {
    const sub = AppState.addEventListener("change", (s) => {
      if (s === "active" && status === "signedIn") refresh();
    });
    return () => sub.remove();
  }, [status, refresh]);

  const value = useMemo<AuthValue>(
    () => ({
      status,
      session,
      authError,
      clearAuthError: () => setAuthError(null),
      login: async (email, password) => {
        const payload = await api("/auth/login", { method: "POST", body: { email, password } });
        await acceptLogin(payload);
      },
      demoLogin: async (role) => {
        const payload = await api("/auth/demo-login", { method: "POST", body: { role } });
        await acceptLogin(payload);
      },
      register: async (body) => {
        const payload = await api("/auth/register-company", { method: "POST", body });
        await acceptLogin(payload);
      },
      googleLogin: async () => {
        setAuthError(null);
        // REMINDER: DO NOT HARDCODE THE URL, OR ADD ANY FALLBACKS OR REDIRECT URLS, THIS BREAKS THE AUTH
        const redirectUrl = Platform.OS === "web" ? `${window.location.origin}/` : Linking.createURL("auth");
        const authUrl = `https://auth.emergentagent.com/?redirect=${encodeURIComponent(redirectUrl)}`;
        if (Platform.OS === "web") {
          window.location.href = authUrl;
          return;
        }
        const result = await WebBrowser.openAuthSessionAsync(authUrl, redirectUrl);
        if (result.type !== "success") return;
        const sid = extractSessionId(result.url);
        if (sid) await exchangeGoogle(sid);
        else setAuthError("Google sign-in was not completed. Please try again.");
      },
      changePassword: async (newPassword, currentPassword) => {
        const payload = await api<SessionPayload>("/auth/change-password", {
          method: "POST",
          body: { new_password: newPassword, current_password: currentPassword },
        });
        setSession(payload);
      },
      refresh,
      logout: async () => {
        try {
          await api("/auth/logout", { method: "POST" });
        } catch {
          // already invalid on server
        }
        await signOutLocal();
      },
      retry: () => {
        restore();
      },
    }),
    [status, session, authError, acceptLogin, exchangeGoogle, refresh, signOutLocal, restore],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth outside AuthProvider");
  return ctx;
}

export function useSession(): SessionPayload {
  const { session } = useAuth();
  if (!session) throw new Error("useSession without session");
  return session;
}
