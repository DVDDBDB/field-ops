import { Redirect } from "expo-router";

import { useAuth } from "@/src/auth";
import { Splash } from "@/src/status-screens";

// Deep-link landing for Google sign-in on native (exp://.../--/auth#session_id=...).
// AuthProvider processes the session id; this screen just routes onward.
export default function AuthCallback() {
  const { status } = useAuth();
  if (status === "loading") return <Splash />;
  return <Redirect href="/" />;
}
