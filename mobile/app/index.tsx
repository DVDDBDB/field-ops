import { Redirect } from "expo-router";

import { useAuth } from "@/src/auth";
import { OfflineScreen, Splash } from "@/src/status-screens";

export default function Index() {
  const { status, session, retry } = useAuth();
  if (status === "loading") return <Splash />;
  if (status === "offline") return <OfflineScreen onRetry={retry} />;
  if (status === "signedOut" || !session) return <Redirect href="/login" />;
  if (session.must_change_password) return <Redirect href="/set-password" />;
  return <Redirect href="/home" />;
}
