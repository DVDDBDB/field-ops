import { useFocusEffect, useRouter } from "expo-router";
import { useCallback, useEffect, useState } from "react";
import { Linking, Platform, View } from "react-native";

import { useSession } from "@/src/auth";
import { promptSeenKey, LocationError, useTracking } from "@/src/tracking/provider";
import { storage } from "@/src/utils/storage";
import { useTheme } from "@/src/theme";
import { Badge, Banner, Button, Card, Icon, space, T } from "@/src/ui";

/** Employee "Today" card: consent → one-tap check-in → live tracking status → check-out. */
export function TodayCard() {
  const { user } = useSession();
  const { day, pending, background, backgroundSupported, checkIn, checkOut } = useTracking();
  const router = useRouter();
  const { colors } = useTheme();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [openSettings, setOpenSettings] = useState(false);
  const [promptSeen, setPromptSeen] = useState<boolean | null>(null);

  useFocusEffect(
    useCallback(() => {
      storage.getItem(promptSeenKey(user.id), "" as string).then((v) => setPromptSeen(!!v));
    }, [user.id]),
  );
  useEffect(() => {
    storage.getItem(promptSeenKey(user.id), "" as string).then((v) => setPromptSeen(!!v));
  }, [user.id, day?.consent]);

  if (!day) {
    return (
      <Card>
        <T color="muted">Loading your day…</T>
      </Card>
    );
  }
  const att = day.attendance;
  const consented = !!day.consent;

  const run = async (fn: () => Promise<void>) => {
    setError(null);
    setOpenSettings(false);
    setBusy(true);
    try {
      await fn();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong");
      if (e instanceof LocationError && !e.canAskAgain && Platform.OS !== "web") setOpenSettings(true);
    } finally {
      setBusy(false);
    }
  };

  const onCheckIn = () => {
    if (!consented) {
      router.push("/consent");
      return;
    }
    run(checkIn);
  };

  return (
    <Card testID="employee-today-card" style={{ gap: space.md }}>
      <View style={{ flexDirection: "row", alignItems: "center", gap: space.sm }}>
        <Icon name="sun" size={18} color="brandPrimary" />
        <T variant="heading" style={{ flex: 1 }}>
          Today
        </T>
        {att?.status === "checked_in" && day.tracking_active ? <Badge label="Tracking on" tone="success" testID="tracking-on-badge" /> : null}
      </View>

      {error ? <Banner message={error} testID="checkin-error-message" /> : null}
      {openSettings ? <Button label="Open Settings" variant="outline" icon="settings" onPress={() => Linking.openSettings()} testID="open-settings-button" /> : null}

      {!att ? (
        <>
          {!consented ? (
            <T variant="bodyStrong" color="warning" testID="consent-needed-message">
              {day.message ?? "Location consent is needed to start your day"}
            </T>
          ) : !day.in_working_hours ? (
            <T color="muted" testID="outside-hours-message">
              Outside working hours ({day.settings.start}–{day.settings.end}).
            </T>
          ) : null}
          <Button
            label="Check in"
            icon="log-in"
            testID="check-in-button"
            loading={busy}
            disabled={!consented && promptSeen !== false}
            onPress={onCheckIn}
          />
          {!consented ? (
            <Button label="Review location sharing" variant="ghost" icon="shield" onPress={() => router.push("/consent")} testID="review-consent-button" />
          ) : null}
        </>
      ) : att.status === "checked_in" ? (
        <>
          <T variant="title" testID="checked-in-label">
            Checked in at {att.check_in.time}
          </T>
          {att.check_in.low_accuracy_label ? (
            <T variant="bodyStrong" color="warning" testID="checkin-low-accuracy">
              {att.check_in.low_accuracy_label}
            </T>
          ) : null}
          <T variant="caption" color="muted" numberOfLines={2}>
            {att.check_in.place}
          </T>
          {day.paused_message ? (
            <Banner tone="warning" message={day.paused_message} testID="tracking-paused-message" />
          ) : !consented ? (
            <Banner tone="warning" message="Location consent is needed to start your day" />
          ) : (
            <T variant="caption" color="onSurfaceSecondary" testID="tracking-status-text">
              Sharing your location · {day.distance_km} km today{pending ? ` · ${pending} waiting to upload` : ""}
              {"\n"}
              {background ? "Keeps tracking when the screen is locked." : backgroundSupported ? "Allow location “All the time” to keep tracking when locked." : "Keep the app open — background tracking needs the installed app."}
            </T>
          )}
          <Button label="Check out" variant="outline" icon="log-out" testID="check-out-button" loading={busy} onPress={() => run(checkOut)} />
        </>
      ) : (
        <>
          <T variant="title" testID="checked-out-label">
            Checked out at {att.check_out?.time}
          </T>
          <T variant="bodyStrong" color="onSurfaceSecondary" testID="working-hours-label">
            Worked {att.working_hours_label} · in at {att.check_in.time}
          </T>
          {!consented ? (
            <T variant="bodyStrong" color="warning" testID="consent-needed-message">
              Location consent is needed to start your day
            </T>
          ) : null}
          <Button
            label="Check in"
            icon="log-in"
            disabled={!(consented && att.check_out?.reason === "consent_withdrawn")}
            loading={busy}
            onPress={() => run(checkIn)}
            testID="check-in-button"
          />
          <T variant="caption" color="muted">
            {att.check_out?.reason === "consent_withdrawn" ? "Tracking stopped when consent was withdrawn." : "You've finished today. See you tomorrow."}
          </T>
        </>
      )}
      <View style={{ height: 1, backgroundColor: colors.divider }} />
      <Button label="My route history" variant="ghost" icon="navigation" onPress={() => router.push(`/route?user=${user.id}`)} testID="my-route-button" />
    </Card>
  );
}
