import { Redirect, Stack } from "expo-router";

import { useAuth } from "@/src/auth";
import { useTheme } from "@/src/theme";
import { OfflineScreen, Splash } from "@/src/status-screens";
import { NotificationsProvider } from "@/src/notifications";
import { PushTapHandler } from "@/src/push";
import { TrackingProvider } from "@/src/tracking/provider";
import { AskAIButton } from "@/src/phase8/AskAIButton";

/** Auth guard for every signed-in screen. */
export default function AppLayout() {
  const { status, session, retry } = useAuth();
  const { colors } = useTheme();
  if (status === "loading") return <Splash />;
  if (status === "offline") return <OfflineScreen onRetry={retry} />;
  if (status !== "signedIn" || !session) return <Redirect href="/login" />;
  if (session.must_change_password) return <Redirect href="/set-password" />;
  return (
    <TrackingProvider>
      <NotificationsProvider>
        <PushTapHandler />
        <Stack screenOptions={{ headerShown: false, contentStyle: { backgroundColor: colors.surface } }} />
        <AskAIButton />
      </NotificationsProvider>
    </TrackingProvider>
  );
}
