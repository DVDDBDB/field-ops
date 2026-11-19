/** Phase 7 push: contextual permission prompt, Expo push token registration and tap → deep link (REQ-283/288). */
import Constants from "expo-constants";
import * as Notifications from "expo-notifications";
import { AndroidImportance } from "expo-notifications";
import { useRouter } from "expo-router";
import { useCallback, useEffect, useState } from "react";
import { Linking, Platform, View } from "react-native";

import { api } from "@/src/api";
import { storage } from "@/src/utils/storage";
import { Button, Card, Icon, space, T } from "@/src/ui";

const DISMISS_KEY = "push-prompt-dismissed";
type PermState = "unknown" | "granted" | "undetermined" | "denied" | "blocked" | "unsupported";

if (Platform.OS !== "web") {
  Notifications.setNotificationHandler({
    handleNotification: async () => ({ shouldShowBanner: true, shouldShowList: true, shouldPlaySound: true, shouldSetBadge: false }),
  });
}

function unsupportedReason(): string | null {
  if (Platform.OS === "web") return "Push notifications work in the phone app";
  if (Constants.executionEnvironment === "storeClient" && Platform.OS === "android") return "Push needs the installed app build (not Expo Go). In-app alerts still work.";
  return null;
}

async function registerToken(): Promise<string | null> {
  if (Platform.OS === "android") {
    await Notifications.setNotificationChannelAsync("default", { name: "FieldPilot alerts", importance: AndroidImportance.HIGH });
  }
  const projectId = Constants.expoConfig?.extra?.eas?.projectId ?? Constants.easConfig?.projectId;
  try {
    const t = await Notifications.getExpoPushTokenAsync(projectId ? { projectId } : undefined);
    await api("/push/tokens", { method: "POST", body: { token: t.data, platform: Platform.OS } });
    return null;
  } catch {
    return "Push isn't available in this build yet. In-app alerts still work.";
  }
}

function toState(p: Notifications.NotificationPermissionsStatus): PermState {
  if (p.granted) return "granted";
  if (p.status === "undetermined") return "undetermined";
  return p.canAskAgain ? "denied" : "blocked";
}

/** Card on Home: explains the benefit first, then asks; denied → retry once; blocked → Open Settings. */
export function PushPrompt() {
  const [state, setState] = useState<PermState>(() => (unsupportedReason() ? "unsupported" : "unknown"));
  const [note, setNote] = useState<string | null>(null);
  const [hidden, setHidden] = useState(true);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (unsupportedReason()) return;
    (async () => {
      const p = await Notifications.getPermissionsAsync();
      const s = toState(p);
      setState(s);
      if (s === "granted") {
        const err = await registerToken();
        if (err) setNote(err);
      }
      setHidden(s === "granted" ? true : Boolean(await storage.getItem(DISMISS_KEY, false)));
    })();
  }, []);

  const ask = useCallback(async () => {
    setBusy(true);
    try {
      const p = await Notifications.requestPermissionsAsync();
      const s = toState(p);
      setState(s);
      if (s === "granted") {
        const err = await registerToken();
        setNote(err);
        if (!err) setHidden(true);
      }
    } finally {
      setBusy(false);
    }
  }, []);

  if (hidden || state === "unknown" || state === "granted" || state === "unsupported") {
    return note ? (
      <T variant="caption" color="muted" testID="push-note">
        {note}
      </T>
    ) : null;
  }
  return (
    <Card testID="push-prompt-card" style={{ gap: space.sm }}>
      <View style={{ flexDirection: "row", gap: space.sm, alignItems: "center" }}>
        <Icon name="bell" size={18} color="brandPrimary" />
        <T variant="bodyStrong" style={{ flex: 1 }}>
          Get alerts on this phone
        </T>
      </View>
      <T color="onSurfaceSecondary">
        {state === "blocked"
          ? "Notifications are turned off for FieldPilot. Turn them on in Settings to get urgent visits and reminders."
          : "We'll notify you about new or changed visits, urgent assignments, reminders and alerts — even when the app is closed."}
      </T>
      <View style={{ flexDirection: "row", gap: space.sm }}>
        {state === "blocked" ? (
          <Button label="Open Settings" icon="settings" compact onPress={() => Linking.openSettings()} testID="push-open-settings-button" />
        ) : (
          <Button label={state === "denied" ? "Try again" : "Turn on notifications"} icon="bell" compact loading={busy} onPress={ask} testID="push-enable-button" />
        )}
        <Button
          label="Not now"
          variant="ghost"
          compact
          testID="push-dismiss-button"
          onPress={() => {
            setHidden(true);
            storage.setItem(DISMISS_KEY, true);
          }}
        />
      </View>
    </Card>
  );
}

/** Opens the deep link carried by a tapped push (REQ-288). Mounted once inside the signed-in layout. */
export function PushTapHandler() {
  const router = useRouter();
  useEffect(() => {
    if (Platform.OS === "web") return;
    const open = (r: Notifications.NotificationResponse | null) => {
      const url = r?.notification.request.content.data?.url;
      if (typeof url === "string" && url) router.push(url as never);
    };
    Notifications.getLastNotificationResponseAsync().then(open).catch(() => null);
    const sub = Notifications.addNotificationResponseReceivedListener(open);
    return () => sub.remove();
  }, [router]);
  return null;
}
