import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";

const ThemeContext = createContext(null);
const KEY = "fp_theme";

function apply(pref) {
  const dark = pref === "dark" || (pref === "system" && window.matchMedia("(prefers-color-scheme: dark)").matches);
  document.documentElement.classList.toggle("dark", dark);
}

// REQ-240: Light/Dark/System saved on the server (shared with mobile); localStorage only avoids a flash.
export function ThemeProvider({ children }) {
  const { session, patchUser } = useAuth();
  const [pref, setPref] = useState(() => localStorage.getItem(KEY) || "system");
  const serverTheme = session?.user?.theme;

  useEffect(() => {
    if (!serverTheme) return;
    setPref(serverTheme);
    localStorage.setItem(KEY, serverTheme);
  }, [serverTheme]);

  useEffect(() => {
    apply(pref);
    const mq = window.matchMedia("(prefers-color-scheme: dark)");
    const on = () => apply(pref);
    mq.addEventListener("change", on);
    return () => mq.removeEventListener("change", on);
  }, [pref]);

  const setTheme = useCallback(
    async (t) => {
      setPref(t);
      localStorage.setItem(KEY, t);
      if (session) {
        patchUser({ theme: t });
        await api("/auth/me/preferences", { method: "PUT", body: { theme: t } }).catch(() => null);
      }
    },
    [session, patchUser],
  );

  return <ThemeContext.Provider value={{ theme: pref, setTheme }}>{children}</ThemeContext.Provider>;
}

export const useThemePref = () => useContext(ThemeContext);
