import { useQuery } from "@tanstack/react-query";
import { useLocalSearchParams, useRouter } from "expo-router";
import { useEffect, useMemo, useState } from "react";
import { FlatList, Pressable, useWindowDimensions, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { api } from "@/src/api";
import { ago, LiveMarker, statusColor, useLiveSocket } from "@/src/live";
import MapView from "@/src/map/MapView";
import { SearchBox } from "@/src/people";
import { useTheme } from "@/src/theme";
import { Avatar, Badge, Button, EmptyState, ErrorState, IconButton, ListRow, radius, Sheet, Skeleton, space, T } from "@/src/ui";

type Fence = { id: string; name: string; type: string; lat: number; lng: number; radius_m: number };

export default function Live() {
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const { height } = useWindowDimensions();
  const { colors } = useTheme();
  const params = useLocalSearchParams<{ focus?: string }>();
  const [q, setQ] = useState("");
  const [selected, setSelected] = useState<string | null>(null);
  const [items, setItems] = useState<LiveMarker[]>([]);
  const [now, setNow] = useState(Date.now());
  const [focus, setFocus] = useState<{ lat: number; lng: number; key: string } | null>(null);

  const live = useQuery({ queryKey: ["live"], queryFn: () => api<{ items: LiveMarker[] }>("/tracking/live"), refetchInterval: 30000 });
  const fences = useQuery({ queryKey: ["geofences"], queryFn: () => api<{ items: Fence[] }>("/geofences") });

  useEffect(() => {
    if (live.data) setItems(live.data.items);
  }, [live.data]);
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 30000);
    return () => clearInterval(t);
  }, []);
  useLiveSocket((m) => {
    setNow(Date.now());
    setItems((prev) => {
      const i = prev.findIndex((p) => p.user.id === m.user.id);
      if (i < 0) return [...prev, m].sort((a, b) => a.user.name.localeCompare(b.user.name));
      const next = prev.slice();
      next[i] = m;
      return next;
    });
  });

  useEffect(() => {
    if (!params.focus || !items.length) return;
    const m = items.find((i) => i.user.id === params.focus);
    if (m) {
      setSelected(m.user.id);
      if (m.last_point) setFocus({ lat: m.last_point.lat, lng: m.last_point.lng, key: `${m.user.id}-${Date.now()}` });
    }
    router.setParams({ focus: undefined });
  }, [params.focus, items, router]);

  const filtered = items.filter((i) => i.user.name.toLowerCase().includes(q.trim().toLowerCase()));
  const markers = useMemo(
    () =>
      items
        .filter((i) => i.last_point)
        .map((i) => ({ id: i.user.id, lat: i.last_point!.lat, lng: i.last_point!.lng, label: i.user.name.split(" ")[0], color: statusColor(colors, i.status) })),
    [items, colors],
  );
  const mapFences = useMemo(
    () => (fences.data?.items ?? []).map((g) => ({ id: g.id, lat: g.lat, lng: g.lng, radius: g.radius_m, name: g.name, color: g.type === "work_area" ? colors.info : colors.brandPrimary })),
    [fences.data, colors],
  );
  const sel = items.find((i) => i.user.id === selected);

  return (
    <View style={{ flex: 1, backgroundColor: colors.surface }} testID="live-map-screen">
      <View style={{ paddingTop: insets.top + space.sm, paddingHorizontal: space.lg, paddingBottom: space.sm, flexDirection: "row", alignItems: "center", gap: space.sm }}>
        <View style={{ flex: 1 }}>
          <T variant="title">Live map</T>
          <T variant="caption" color="muted" testID="live-count">
            {items.length} checked in today · updates live
          </T>
        </View>
        <IconButton icon="clipboard" onPress={() => router.push("/attendance")} testID="live-attendance-button" label="Today's attendance" />
        <IconButton icon="alert-triangle" onPress={() => router.push("/exceptions")} testID="live-exceptions-button" label="Exceptions" />
      </View>
      <View style={{ height: Math.round(height * 0.4), marginHorizontal: space.lg, borderRadius: radius.lg, overflow: "hidden", borderWidth: 1, borderColor: colors.border }} testID="live-map-area">
        <MapView
          markers={markers}
          geofences={mapFences}
          fitKey={live.data ? "loaded" : undefined}
          focus={focus}
          onMarkerPress={setSelected}
          testID="live-map"
        />
      </View>
      <View style={{ paddingHorizontal: space.lg, paddingTop: space.md, gap: space.sm }}>
        <SearchBox value={q} onChangeText={setQ} placeholder="Search by name" testID="live-search-input" />
        <View style={{ flexDirection: "row", gap: space.md, flexWrap: "wrap" }}>
          {(["moving", "idle", "no_signal", "checked_out"] as const).map((s) => (
            <View key={s} style={{ flexDirection: "row", alignItems: "center", gap: space.xs }}>
              <View style={{ width: 10, height: 10, borderRadius: 5, backgroundColor: statusColor(colors, s) }} />
              <T variant="caption" color="muted">
                {{ moving: "Moving", idle: "Idle", no_signal: "No signal", checked_out: "Checked out" }[s]}
              </T>
            </View>
          ))}
        </View>
      </View>
      {live.isLoading ? (
        <View style={{ padding: space.lg, gap: space.sm }}>
          <Skeleton />
          <Skeleton />
        </View>
      ) : live.error ? (
        <ErrorState message={(live.error as Error).message} onRetry={() => live.refetch()} />
      ) : (
        <FlatList
          data={filtered}
          keyExtractor={(i) => i.user.id}
          contentContainerStyle={{ padding: space.lg, gap: space.sm }}
          testID="live-list"
          renderItem={({ item }) => (
            <Pressable
              testID={`live-row-${item.user.id}`}
              onPress={() => {
                setSelected(item.user.id);
                if (item.last_point) setFocus({ lat: item.last_point.lat, lng: item.last_point.lng, key: `${item.user.id}-${Date.now()}` });
              }}
              style={({ pressed }) => ({ flexDirection: "row", alignItems: "center", gap: space.md, padding: space.md, borderRadius: radius.md, backgroundColor: colors.surfaceSecondary, borderWidth: 1, borderColor: colors.border, opacity: pressed ? 0.75 : 1 })}
            >
              <Avatar name={item.user.name} size={40} />
              <View style={{ flex: 1, minWidth: 0 }}>
                <T variant="bodyStrong" numberOfLines={1}>
                  {item.user.name}
                </T>
                <T variant="caption" color="muted" numberOfLines={1}>
                  {item.last_point ? `Updated ${ago(item.last_point.recorded_at, now)}` : "No position yet"} · {item.distance_km} km
                </T>
                {item.risk.length ? <T variant="caption" color="error" numberOfLines={1}>{item.risk[0]}</T> : null}
              </View>
              <View style={{ flexDirection: "row", alignItems: "center", gap: space.xs, flexShrink: 0, maxWidth: 140 }}>
                <View style={{ width: 10, height: 10, borderRadius: 5, backgroundColor: statusColor(colors, item.status) }} />
                <T variant="label" color="onSurfaceSecondary" numberOfLines={2} testID={`live-status-${item.user.id}`}>
                  {item.status_label}
                </T>
              </View>
            </Pressable>
          )}
          ListEmptyComponent={<EmptyState icon="map-pin" title={q ? "No matches" : "No one checked in yet"} body={q ? "Try another name." : "Employees appear here once they check in."} testID="live-empty" />}
        />
      )}
      <Sheet visible={!!sel} onClose={() => setSelected(null)} title={sel?.user.name ?? ""} testID="live-marker-card">
        {sel ? (
          <View style={{ gap: space.md }}>
            <View style={{ flexDirection: "row", gap: space.sm, flexWrap: "wrap" }}>
              <Badge label={sel.status_label} tone={sel.status === "moving" ? "success" : sel.status === "idle" ? "warning" : sel.status === "no_signal" ? "error" : "neutral"} testID="live-card-status" />
              {sel.risk.map((r) => (
                <Badge key={r} label={r} tone="error" testID="live-card-risk" />
              ))}
            </View>
            <View>
              <ListRow icon="clock" label="Last update" value={sel.last_point ? `${ago(sel.last_point.recorded_at, now)} (${sel.last_point.time})` : "No position yet"} testID="live-card-last-update" />
              <ListRow icon="crosshair" label="Accuracy" value={sel.last_point?.accuracy != null ? `±${Math.round(sel.last_point.accuracy)} m` : "—"} testID="live-card-accuracy" />
              <ListRow icon="battery" label="Battery" value={sel.last_point?.battery != null ? `${Math.round(sel.last_point.battery * 100)}%` : "Not available"} />
              <ListRow icon="trending-up" label="Distance today" value={`${sel.distance_km} km`} testID="live-card-distance" />
              <ListRow icon="log-in" label="Checked in" value={sel.checked_in_at ? `${sel.checked_in_at}${sel.checked_out_at ? ` · out ${sel.checked_out_at}` : ""}` : "—"} last />
            </View>
            <Button
              label="View route"
              icon="navigation"
              testID="live-card-view-route-button"
              onPress={() => {
                const id = sel.user.id;
                setSelected(null);
                router.push(`/route?user=${id}`);
              }}
            />
          </View>
        ) : null}
      </Sheet>
    </View>
  );
}
