import { useRouter } from "expo-router";
import { useRef, useState } from "react";
import { Linking, Platform, Pressable, View } from "react-native";

import { ApiError } from "@/src/api";
import { useTheme } from "@/src/theme";
import { currentFix, LocationError, useTracking } from "@/src/tracking/provider";
import { Banner, Button, Icon, Input, radius, Sheet, space, T } from "@/src/ui";
import { useCompanyNow } from "@/src/pickers";
import { pendingStatus, runVisitAction, useVisitQueue } from "@/src/visits/queue";
import { Meeting, metres, priorityColor, statusColor, STATUS_LABELS } from "@/src/visits/types";

export function Pill({ label, color, testID }: { label: string; color: string; testID?: string }) {
  return (
    <View testID={testID} style={{ flexDirection: "row", alignItems: "center", gap: 6, paddingHorizontal: space.sm, paddingVertical: 2, borderRadius: radius.pill, backgroundColor: `${color}1F`, alignSelf: "flex-start", flexShrink: 0 }}>
      <View style={{ width: 8, height: 8, borderRadius: 4, backgroundColor: color }} />
      <T variant="label" style={{ color }} numberOfLines={1}>
        {label}
      </T>
    </View>
  );
}

export function SyncBanner() {
  const { items, lastError } = useVisitQueue();
  if (!items.length && !lastError) return null;
  return (
    <View style={{ gap: space.sm }}>
      {items.length ? <Banner tone="warning" message={`${items.length} ${items.length === 1 ? "item" : "items"} waiting to sync`} testID="sync-pending-banner" /> : null}
      {lastError ? <Banner message={`Couldn't sync: ${lastError}`} testID="sync-error-banner" /> : null}
    </View>
  );
}

/** Status shown to the user: server truth, or the optimistic one while queued actions wait to sync. */
export function useEffectiveStatus(m: Meeting) {
  const { items } = useVisitQueue();
  const p = pendingStatus(m.id, items);
  return { status: p ?? m.status, waiting: !!p };
}

export function MeetingCard({ m, actions, testID }: { m: Meeting; actions?: boolean; testID?: string }) {
  const router = useRouter();
  const { colors } = useTheme();
  const { status, waiting } = useEffectiveStatus(m);
  const pc = priorityColor(colors, m.priority);
  return (
    <View testID={testID ?? `meeting-card-${m.id}`} style={{ flexDirection: "row", backgroundColor: colors.surfaceSecondary, borderRadius: radius.lg, borderWidth: 1, borderColor: colors.border, overflow: "hidden" }}>
      <View style={{ width: 5, backgroundColor: pc }} />
      <View style={{ flex: 1, padding: space.md, gap: space.sm, minWidth: 0 }}>
        <Pressable onPress={() => router.push(`/meeting/${m.id}`)} testID={`meeting-open-${m.id}`} style={({ pressed }) => ({ gap: 4, opacity: pressed ? 0.7 : 1 })}>
          <View style={{ flexDirection: "row", alignItems: "center", gap: space.sm }}>
            <T variant="heading" style={{ fontSize: 15 }} testID={`meeting-time-${m.id}`}>
              {m.start_time}
            </T>
            <T variant="caption" color="muted">
              {m.duration_min} min · {m.timing === "fixed" ? "Fixed" : "Flexible"}
            </T>
            <View style={{ flex: 1 }} />
            {m.is_demo ? <T variant="label" color="warning">Demo</T> : null}
          </View>
          <T variant="bodyStrong" numberOfLines={1} testID={`meeting-customer-${m.id}`}>
            {m.customer.name}
          </T>
          <T variant="caption" color="muted" numberOfLines={1}>
            {[m.purpose, m.site.address].filter(Boolean).join(" · ")}
          </T>
          <View style={{ flexDirection: "row", flexWrap: "wrap", gap: space.sm, marginTop: 2 }}>
            <Pill label={m.priority_label} color={pc} testID={`meeting-priority-${m.id}`} />
            <Pill label={waiting ? `${STATUS_LABELS[status]} · waiting to sync` : STATUS_LABELS[status]} color={statusColor(colors, status)} testID={`meeting-status-${m.id}`} />
            {m.arrival?.flag ? <Pill label={m.arrival.flag} color={colors.error} /> : null}
          </View>
          {m.carried_from_label ? <T variant="caption" color="warning" testID={`meeting-carried-${m.id}`}>{m.carried_from_label}</T> : null}
          {m.repeat_label ? <T variant="caption" color="muted" testID={`meeting-repeat-${m.id}`}>Repeats: {m.repeat_label}</T> : null}
        </Pressable>
        {actions ? <MeetingActions m={m} compact /> : null}
      </View>
    </View>
  );
}

/** One-tap Arrived / Depart / Write report with GPS radius checks and "Check in with reason". */
export function MeetingActions({ m, compact, onDone }: { m: Meeting; compact?: boolean; onDone?: () => void }) {
  const router = useRouter();
  const { day } = useTracking();
  const { status } = useEffectiveStatus(m);
  const { today } = useCompanyNow();
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [farAway, setFarAway] = useState(false);
  const [settings, setSettings] = useState(false);
  const [reasonOpen, setReasonOpen] = useState(false);
  const [reason, setReason] = useState("");
  const [note, setNote] = useState<string | null>(null);

  const checkedIn = day?.attendance?.status === "checked_in";
  const inFlight = useRef(false);
  const run = async (key: string, fn: () => Promise<"sent" | "queued">) => {
    if (inFlight.current) return; // ignore double taps while a request is running
    inFlight.current = true;
    setError(null);
    setNote(null);
    setSettings(false);
    setBusy(key);
    try {
      const r = await fn();
      if (r === "queued") setNote("Saved on this device. It will sync when you're back online.");
      setFarAway(false);
      setReasonOpen(false);
      onDone?.();
    } catch (e) {
      const msg = e instanceof Error ? e.message : "Something went wrong";
      setError(msg);
      setFarAway(msg.startsWith("You are "));
      if (e instanceof LocationError && !e.canAskAgain && Platform.OS !== "web") setSettings(true);
    } finally {
      inFlight.current = false;
      setBusy(null);
    }
  };

  const fixBody = async () => {
    const loc = await currentFix();
    return { lat: loc.coords.latitude, lng: loc.coords.longitude, accuracy: loc.coords.accuracy, is_mock: !!(loc as any).mocked };
  };

  const arrive = (withReason?: string) =>
    run(withReason ? "reason" : "arrive", async () => {
      if (!checkedIn && day) throw new ApiError("Check in for the day first", 400);
      const body = { ...(await fixBody()), reason: withReason || undefined };
      return runVisitAction({
        kind: "arrive",
        meetingId: m.id,
        body,
        offlineCheck: () => {
          if (m.site.lat == null || m.site.lng == null) return;
          const d = Math.round(metres({ lat: m.site.lat, lng: m.site.lng }, body));
          if (d > m.site.radius_m && !withReason) throw new ApiError(`You are ${d} m from the site. Move closer to check in.`, 400);
        },
      });
    });

  const depart = () =>
    run("depart", async () => {
      let body: Record<string, unknown> = {};
      try {
        body = await fixBody();
      } catch {
        // departure still records without a fix
      }
      return runVisitAction({ kind: "depart", meetingId: m.id, body });
    });

  const size = compact ? { compact: true } : {};
  return (
    <View style={{ gap: space.sm }}>
      {error ? <Banner message={error} testID={`meeting-action-error-${m.id}`} /> : null}
      {note ? <Banner tone="success" message={note} testID={`meeting-action-queued-${m.id}`} /> : null}
      {settings ? <Button label="Open Settings" variant="outline" icon="settings" onPress={() => Linking.openSettings()} testID="visit-open-settings-button" /> : null}
      <View style={{ flexDirection: "row", gap: space.sm, flexWrap: "wrap" }}>
        {status === "planned" && (!today || m.date <= today) ? (
          <Button {...size} label="Arrived" icon="map-pin" loading={busy === "arrive"} disabled={!!busy} onPress={() => arrive()} testID={`meeting-arrive-button-${m.id}`} style={{ flexGrow: 1 }} />
        ) : null}
        {status === "planned" && farAway ? (
          <Button {...size} label="Check in with reason" variant="outline" icon="edit-3" disabled={!!busy} onPress={() => setReasonOpen(true)} testID={`meeting-arrive-reason-button-${m.id}`} style={{ flexGrow: 1 }} />
        ) : null}
        {status === "in_progress" ? (
          <Button {...size} label="Depart" variant="outline" icon="log-out" loading={busy === "depart"} disabled={!!busy} onPress={depart} testID={`meeting-depart-button-${m.id}`} style={{ flexGrow: 1 }} />
        ) : null}
        {(status === "in_progress" || status === "report_pending") && !m.report ? (
          <Button {...size} label="Write report" icon="file-text" onPress={() => router.push(`/report?meeting=${m.id}`)} testID={`meeting-report-button-${m.id}`} style={{ flexGrow: 1 }} />
        ) : null}
      </View>
      <Sheet visible={reasonOpen} onClose={() => setReasonOpen(false)} title="Check in with reason" testID="arrive-reason-sheet">
        <View style={{ gap: space.md }}>
          <T color="muted">Your supervisor will see this arrival flagged as outside the site radius.</T>
          <Input label="Reason" value={reason} onChangeText={setReason} placeholder="e.g. Site gate closed, waiting outside" testID="arrive-reason-input" multiline />
          {error && reasonOpen && !farAway ? <Banner message={error} /> : null}
          <Button label="Check in" icon="map-pin" disabled={!reason.trim()} loading={busy === "reason"} onPress={() => arrive(reason.trim())} testID="arrive-reason-submit-button" />
        </View>
      </Sheet>
    </View>
  );
}

export function InfoLine({ icon, text, testID, onPress }: { icon: any; text: string; testID?: string; onPress?: () => void }) {
  const content = (
    <View style={{ flexDirection: "row", gap: space.sm, alignItems: onPress ? "center" : "flex-start", minHeight: onPress ? 44 : 24 }}>
      <Icon name={icon} size={16} color={onPress ? "brandPrimary" : "muted"} />
      <T style={{ flex: 1 }} color={onPress ? "brandPrimary" : "onSurface"} testID={testID}>
        {text}
      </T>
    </View>
  );
  return onPress ? (
    <Pressable onPress={onPress} hitSlop={6} style={({ pressed }) => ({ opacity: pressed ? 0.6 : 1 })}>
      {content}
    </Pressable>
  ) : (
    content
  );
}
