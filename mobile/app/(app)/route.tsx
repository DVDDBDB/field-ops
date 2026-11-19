import { useQuery } from "@tanstack/react-query";
import { useLocalSearchParams } from "expo-router";
import { useEffect, useMemo, useRef, useState } from "react";
import { LayoutChangeEvent, Pressable, ScrollView, useWindowDimensions, View } from "react-native";

import { api, Person } from "@/src/api";
import { useSession } from "@/src/auth";
import MapView from "@/src/map/MapView";
import { SelectField } from "@/src/select";
import { useTheme } from "@/src/theme";
import { Badge, Card, Chip, EmptyState, ErrorState, Icon, IconButton, radius, ScreenHeader, SectionTitle, Skeleton, space, T } from "@/src/ui";

type Pt = { id: string; lat: number; lng: number; accuracy: number | null; time: string; risk: string[]; is_mock: boolean };
type Route = {
  user: { id: string; name: string };
  date: string;
  is_sample: boolean;
  points: Pt[];
  summary: { distance_km: number; first_time: string | null; last_time: string | null; stops_count: number; point_count: number; excluded_low_accuracy: number };
  stops: { lat: number; lng: number; arrival: string; departure: string; duration_min: number }[];
  events: { type: string; label: string; time: string }[];
  risk: string[];
  message: string | null;
};

const RISK_LABEL: Record<string, string> = { mock: "Mock location", impossible_jump: "Impossible jump", low_accuracy: "Low accuracy" };
const SPEEDS = [1, 4, 16];

function shift(date: string, days: number) {
  const d = new Date(`${date}T12:00:00Z`);
  d.setUTCDate(d.getUTCDate() + days);
  return d.toISOString().slice(0, 10);
}

function todayLocal(tz: string) {
  try {
    return new Intl.DateTimeFormat("en-CA", { timeZone: tz, year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date());
  } catch {
    return new Date().toISOString().slice(0, 10);
  }
}

function Slider({ value, max, onChange }: { value: number; max: number; onChange: (v: number) => void }) {
  const { colors } = useTheme();
  const width = useRef(1);
  const seek = (x: number) => onChange(Math.max(0, Math.min(max, Math.round((x / width.current) * max))));
  const pct = max > 0 ? (value / max) * 100 : 0;
  return (
    <View
      testID="route-playback-slider"
      onLayout={(e: LayoutChangeEvent) => (width.current = e.nativeEvent.layout.width || 1)}
      onStartShouldSetResponder={() => true}
      onResponderGrant={(e) => seek(e.nativeEvent.locationX)}
      onResponderMove={(e) => seek(e.nativeEvent.locationX)}
      style={{ height: 32, justifyContent: "center" }}
    >
      <View style={{ height: 6, borderRadius: 3, backgroundColor: colors.surfaceTertiary }}>
        <View style={{ width: `${pct}%`, height: 6, borderRadius: 3, backgroundColor: colors.brandPrimary }} />
      </View>
      <View pointerEvents="none" style={{ position: "absolute", left: `${pct}%`, marginLeft: -9, width: 18, height: 18, borderRadius: 9, backgroundColor: colors.brandPrimary, borderWidth: 3, borderColor: colors.surfaceSecondary }} />
    </View>
  );
}

export default function RouteHistory() {
  const params = useLocalSearchParams<{ user?: string; date?: string }>();
  const { user: me, company } = useSession();
  const today = todayLocal(company.timezone);
  const { colors } = useTheme();
  const { height } = useWindowDimensions();
  const isEmployee = me.role === "field_employee";
  const [userId, setUserId] = useState<string>(params.user ?? (isEmployee ? me.id : ""));
  const [date, setDate] = useState<string>(params.date ?? today);
  const [idx, setIdx] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(1);
  const [showAll, setShowAll] = useState(false);

  const people = useQuery({
    queryKey: ["users", "fe-picker"],
    queryFn: () => api<{ items: Person[] }>("/users?role=field_employee&limit=500"),
    enabled: !isEmployee,
  });
  const q = useQuery({ queryKey: ["route", userId, date], queryFn: () => api<Route>(`/tracking/users/${userId}/route?date=${date}`), enabled: !!userId });
  const pts = q.data?.points ?? [];

  useEffect(() => {
    setIdx(0);
    setPlaying(false);
  }, [userId, date]);
  useEffect(() => {
    if (!playing) return;
    const t = setInterval(() => {
      setIdx((i) => {
        if (i >= pts.length - 1) {
          setPlaying(false);
          return i;
        }
        return i + 1;
      });
    }, 1000 / (speed * 2));
    return () => clearInterval(t);
  }, [playing, speed, pts.length]);

  const route = useMemo(
    () => (pts.length ? { points: pts.map((p) => [p.lat, p.lng] as [number, number]), stops: (q.data?.stops ?? []).map((s) => [s.lat, s.lng] as [number, number]), color: colors.brandPrimary } : null),
    [pts, q.data?.stops, colors.brandPrimary],
  );
  const head = pts[idx];
  const playhead = useMemo(() => (head && (playing || idx > 0) ? { lat: head.lat, lng: head.lng } : null), [head, playing, idx]);
  const d = q.data;

  return (
    <View style={{ flex: 1, backgroundColor: colors.surface }} testID="route-history-screen">
      <ScreenHeader title="Route history" subtitle={d?.user.name} back />
      <ScrollView contentContainerStyle={{ padding: space.lg, gap: space.lg, paddingBottom: space.xxl }}>
        {!isEmployee ? (
          <SelectField
            label="Employee"
            placeholder="Choose an employee"
            testID="route-employee-select"
            options={(people.data?.items ?? []).map((p) => ({ value: p.id, label: p.name, sub: p.regions.map((r) => r.name).join(", ") || undefined }))}
            value={userId ? [userId] : []}
            onChange={(v) => v[0] && setUserId(v[0])}
          />
        ) : null}
        <View style={{ flexDirection: "row", alignItems: "center", gap: space.sm }}>
          <IconButton icon="chevron-left" onPress={() => setDate(shift(date, -1))} testID="route-prev-day-button" label="Previous day" />
          <View style={{ flex: 1, alignItems: "center" }}>
            <T variant="heading" testID="route-date-label">
              {new Date(`${date}T12:00:00Z`).toLocaleDateString("en-IN", { weekday: "short", day: "numeric", month: "short", year: "numeric", timeZone: "UTC" })}
            </T>
            <Pressable onPress={() => setDate(today)} testID="route-today-button" hitSlop={8}>
              <T variant="caption" color="brandPrimary">
                Today
              </T>
            </Pressable>
          </View>
          <View style={{ opacity: date >= today ? 0.4 : 1 }} pointerEvents={date >= today ? "none" : "auto"}>
            <IconButton icon="chevron-right" onPress={() => setDate(shift(date, 1))} testID="route-next-day-button" label="Next day" />
          </View>
        </View>

        {!userId ? (
          <EmptyState icon="user" title="Pick an employee" body="Choose someone from your team to see their route." />
        ) : q.isLoading ? (
          <Skeleton height={260} />
        ) : q.error ? (
          <ErrorState message={(q.error as Error).message} onRetry={() => q.refetch()} />
        ) : !pts.length ? (
          <Card>
            <EmptyState icon="map" title="No location data for this day" testID="route-no-data" />
          </Card>
        ) : (
          <>
            <View style={{ height: Math.round(height * 0.36), borderRadius: radius.lg, overflow: "hidden", borderWidth: 1, borderColor: colors.border }}>
              <MapView route={route} playhead={playhead} testID="route-map" />
            </View>
            <Card testID="route-summary">
              <View style={{ flexDirection: "row", alignItems: "center", gap: space.sm, marginBottom: space.sm, flexWrap: "wrap" }}>
                <T variant="heading" style={{ flex: 1 }}>
                  Day summary
                </T>
                {d!.is_sample ? <Badge label="Sample data" tone="demo" testID="route-sample-badge" /> : null}
              </View>
              <View style={{ flexDirection: "row", gap: space.md }}>
                {[
                  ["Distance", `${d!.summary.distance_km} km`, "route-distance"],
                  ["First / last", `${d!.summary.first_time} – ${d!.summary.last_time}`, "route-first-last"],
                  ["Stops", String(d!.summary.stops_count), "route-stops-count"],
                ].map(([l, v, id]) => (
                  <View key={id} style={{ flex: 1, backgroundColor: colors.surfaceTertiary, borderRadius: radius.md, padding: space.md }}>
                    <T variant="caption" color="muted">
                      {l}
                    </T>
                    <T variant="bodyStrong" testID={id}>
                      {v}
                    </T>
                  </View>
                ))}
              </View>
              <T variant="caption" color="muted" style={{ marginTop: space.sm }}>
                {d!.summary.point_count} recorded points{d!.summary.excluded_low_accuracy ? ` · ${d!.summary.excluded_low_accuracy} low-accuracy points excluded from distance` : ""}
              </T>
              {d!.risk.map((r) => (
                <T key={r} variant="bodyStrong" color="error" style={{ marginTop: space.xs }} testID="route-risk-flag">
                  {r}
                </T>
              ))}
            </Card>

            <Card testID="route-playback">
              <View style={{ flexDirection: "row", alignItems: "center", gap: space.md }}>
                <Pressable
                  testID="route-play-button"
                  onPress={() => {
                    if (idx >= pts.length - 1) setIdx(0);
                    setPlaying((p) => !p);
                  }}
                  style={{ width: 48, height: 48, borderRadius: 24, backgroundColor: colors.brandPrimary, alignItems: "center", justifyContent: "center" }}
                >
                  <Icon name={playing ? "pause" : "play"} size={20} color="onBrandPrimary" />
                </Pressable>
                <View style={{ flex: 1 }}>
                  <T variant="title" testID="route-playback-clock">
                    {head?.time ?? "--:--"}
                  </T>
                  <T variant="caption" color="muted">
                    Point {idx + 1} of {pts.length}
                  </T>
                </View>
                <View style={{ flexDirection: "row", gap: space.xs }}>
                  {SPEEDS.map((s) => (
                    <Chip key={s} label={`${s}×`} selected={speed === s} onPress={() => setSpeed(s)} testID={`route-speed-${s}x`} />
                  ))}
                </View>
              </View>
              <Slider value={idx} max={Math.max(0, pts.length - 1)} onChange={setIdx} />
            </Card>

            <View>
              <SectionTitle>{`Stops (${d!.stops.length})`}</SectionTitle>
              <Card style={{ paddingVertical: space.xs }} testID="route-stops-list">
                {d!.stops.length ? (
                  d!.stops.map((s, i) => (
                    <View key={i} style={{ flexDirection: "row", paddingVertical: space.sm, borderTopWidth: i ? 1 : 0, borderTopColor: colors.divider, gap: space.sm }}>
                      <T variant="bodyStrong" style={{ flex: 1 }}>
                        {s.arrival} – {s.departure}
                      </T>
                      <T color="muted">{s.duration_min} min</T>
                    </View>
                  ))
                ) : (
                  <T color="muted" style={{ paddingVertical: space.sm }}>
                    No stops of 5 min or more.
                  </T>
                )}
              </Card>
            </View>

            <View>
              <SectionTitle>Timeline</SectionTitle>
              <Card style={{ paddingVertical: space.xs }} testID="route-timeline">
                {d!.events.length ? (
                  d!.events.map((e, i) => (
                    <View key={i} style={{ flexDirection: "row", gap: space.md, paddingVertical: space.sm, borderTopWidth: i ? 1 : 0, borderTopColor: colors.divider }}>
                      <T variant="bodyStrong" style={{ width: 48 }}>
                        {e.time}
                      </T>
                      <T style={{ flex: 1 }}>{e.label}</T>
                    </View>
                  ))
                ) : (
                  <T color="muted" style={{ paddingVertical: space.sm }}>
                    No events.
                  </T>
                )}
              </Card>
            </View>

            <View>
              <SectionTitle>Recorded points</SectionTitle>
              <Card style={{ paddingVertical: space.xs }} testID="route-points-list">
                {(showAll ? pts : pts.slice(0, 25)).map((p, i) => (
                  <View key={p.id} style={{ flexDirection: "row", gap: space.md, paddingVertical: 6, borderTopWidth: i ? 1 : 0, borderTopColor: colors.divider, alignItems: "center" }}>
                    <T variant="caption" style={{ width: 44 }}>
                      {p.time}
                    </T>
                    <T variant="caption" color="muted" style={{ width: 64 }}>
                      {p.accuracy != null ? `±${Math.round(p.accuracy)} m` : "—"}
                    </T>
                    <T variant="caption" color={p.risk.length ? "error" : "muted"} style={{ flex: 1 }} numberOfLines={1}>
                      {p.risk.length ? p.risk.map((r) => RISK_LABEL[r] ?? r).join(", ") : "OK"}
                    </T>
                  </View>
                ))}
                {pts.length > 25 ? (
                  <Pressable onPress={() => setShowAll((s) => !s)} style={{ paddingVertical: space.sm }} testID="route-points-toggle">
                    <T variant="bodyStrong" color="brandPrimary">
                      {showAll ? "Show fewer" : `Show all ${pts.length} points`}
                    </T>
                  </Pressable>
                ) : null}
              </Card>
            </View>
          </>
        )}
      </ScrollView>
    </View>
  );
}
