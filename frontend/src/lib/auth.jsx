import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { api, ApiError, getToken, setToken, setUnauthorizedHandler } from "@/lib/api";
import { queryClient } from "@/lib/query";

const AuthContext = createContext(null);

function extractSessionId(s) {
  const m = (s || "").match(/[#?&]session_id=([^&#]+)/);
  return m ? decodeURIComponent(m[1]) : null;
}

export function AuthProvider({ children }) {
  const [status, setStatus] = useState("loading");
  const [session, setSession] = useState(null);
  const [authError, setAuthError] = useState(null);
  const busy = useRef(false);

  const signOutLocal = useCallback(() => {
    setToken(null);
    queryClient.clear();
    setSession(null);
    setStatus("signedOut");
  }, []);

  // REQ-237: second check — field employees never get the dashboard on web.
  const checkAccess = useCallback(async () => {
    const acc = await api("/web/access");
    if (!acc?.allowed) {
      try {
        await api("/auth/logout", { method: "POST" });
      } catch {
        /* already invalid */
      }
      throw new ApiError(acc?.message || "The web dashboard is for managers. Please use the FieldPilot mobile app.", 403);
    }
  }, []);

  const accept = useCallback(
    async (payload) => {
      setToken(payload.token);
      try {
        await checkAccess();
      } catch (e) {
        signOutLocal();
        throw e;
      }
      queryClient.clear();
      const { token: _t, ...rest } = payload;
      setSession(rest);
      setAuthError(null);
      setStatus("signedIn");
    },
    [checkAccess, signOutLocal],
  );

  const restore = useCallback(async () => {
    setStatus("loading");
    const sid = extractSessionId(window.location.hash) ?? extractSessionId(window.location.search);
    if (sid && !busy.current) {
      busy.current = true;
      window.history.replaceState(null, "", window.location.pathname);
      try {
        await accept(await api("/auth/google", { method: "POST", body: { session_id: sid } }));
      } catch (e) {
        setAuthError(e.message || "Google sign-in failed");
        signOutLocal();
      } finally {
        busy.current = false;
      }
      return;
    }
    if (!getToken()) return setStatus("signedOut");
    try {
      const me = await api("/auth/me");
      await checkAccess();
      setSession(me);
      setStatus("signedIn");
    } catch (e) {
      if (e instanceof ApiError && e.status === 0) setStatus("offline");
      else {
        if (e.status === 403) setAuthError(e.message);
        signOutLocal();
      }
    }
  }, [accept, checkAccess, signOutLocal]);

  useEffect(() => {
    setUnauthorizedHandler(() => signOutLocal());
    restore();
    return () => setUnauthorizedHandler(null);
  }, [restore, signOutLocal]);

  const refresh = useCallback(async () => {
    try {
      setSession(await api("/auth/me"));
    } catch {
      /* handled globally */
    }
  }, []);

  const value = useMemo(
    () => ({
      status,
      session,
      authError,
      setAuthError,
      refresh,
      retry: restore,
      patchUser: (patch) => setSession((s) => (s ? { ...s, user: { ...s.user, ...patch } } : s)),
      login: async (email, password) => accept(await api("/auth/login", { method: "POST", body: { email, password } })),
      demoLogin: async (role) => accept(await api("/auth/demo-login", { method: "POST", body: { role } })),
      googleLogin: () => {
        setAuthError(null);
        // REMINDER: DO NOT HARDCODE THE URL, OR ADD ANY FALLBACKS OR REDIRECT URLS, THIS BREAKS THE AUTH
        const redirectUrl = window.location.origin + "/";
        window.location.href = `https://auth.emergentagent.com/?redirect=${encodeURIComponent(redirectUrl)}`;
      },
      changePassword: async (new_password) => setSession(await api("/auth/change-password", { method: "POST", body: { new_password } })),
      logout: async () => {
        try {
          await api("/auth/logout", { method: "POST" });
        } catch {
          /* already invalid */
        }
        signOutLocal();
      },
    }),
    [status, session, authError, refresh, restore, accept, signOutLocal],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  return useContext(AuthContext);
}

export function useSession() {
  return useContext(AuthContext).session;
}
