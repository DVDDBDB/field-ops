import { useQuery } from "@tanstack/react-query";
import { useRouter } from "expo-router";
import { useEffect, useMemo, useRef, useState } from "react";
import { FlatList, Pressable, RefreshControl, ScrollView, View } from "react-native";

import { api } from "@/src/api";
import { useSession } from "@/src/auth";
import MapView from "@/src/map/MapView";
import { SelectField } from "@/src/select";
import { useTheme } from "@/src/theme";
import { Chip, EmptyState, ErrorState, IconButton, radius, ScreenHeader, Skeleton, space, T } from "@/src/ui";
import { MeetingCard, Pill, SyncBanner } from "@/src/visits/components";
import { addDays, dayLabel, Meeting, priorityColor, statusColor, weekStart } from "@/src/visits/types";

type View3 = "list" | "calendar" | "map";
const HOUR_H = 56;

function DayGrid({ items, onOpen }: { items: Meeting[]; onOpen: (id: string) => void }) {
  const { colors } = useTheme();
  const hours = useMemo(() => {
    const hs = items.map((m) => Number(m.start_time.slice(0, 2)));
    const from = Math.min(8, ...hs);
    const to = Math.max(20, ...items.map((m) => Math.min(23, Number(m.end_time.slice(0, 2)) + 1)));
    return { from, to };
  }, [items]);
  const top = (t: string) => (Number(t.slice(0, 2)) - hours.from + Number(t.slice(3, 5)) / 60) * HOUR_H;
  // side-by-side lanes for overlapping meetings
  const lanes = useMemo(() => {
    const mins = (t: string) => Number(t.slice(0, 2)) * 60 + Number(t.slice(3, 5));
    const out: Record<string, { lane: number; of: number }> = {};
    let cluster: { id: string; lane: number }[] = [];
    let clusterEnd = -1;
    const ends: number[] = [];
    const close = () => cluster.forEach((c) => (out[c.id] = { lane: c.lane, of: Math.max(1, ends.length) }));
    [...items].sort((a, b) => mins(a.start_time) - mins(b.start_time)).forEach((m) => {
      const st = mins(m.start_time);
      const en = st + Math.max(m.duration_min, 30);
      if (st >= clusterEnd && cluster.length) {
        close();
        cluster = [];
        ends.length = 0;
      }
      let lane = ends.findIndex((e) => e <= st);
      if (lane < 0) lane = ends.push(en) - 1;
      else ends[lane] = en;
      cluster.push({ id: m.id, lane });
      clusterEnd = Math.max(clusterEnd, en);
    });
    close();
    return out;
  }, [items]);
  const [w, setW] = useState(0);
  const ref = useRef<any>(null);
  const first = items[0]?.start_time;
  useEffect(() => {
    if (!first) return;
    const t = setTimeout(() => ref.current?.scrollTo({ y: Math.max(0, top(first) - HOUR_H / 2), animated: false }), 50);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [first]);
  return (
    <ScrollView ref={ref} contentContainerStyle={{ padding: space.lg, paddingBottom: space.xl }} testID="calendar-day-view">
      <View style={{ height: (hours.to - hours.from + 1) * HOUR_H }} onLayout={(e) => setW(e.nativeEvent.layout.width)}>
        {Array.from({ length: hours.to - hours.from + 1 }, (_, i) => (
          <View key={i} style={{ position: "absolute", top: i * HOUR_H, left: 0, right: 0, flexDirection: "row", gap: space.sm }}>
            <T variant="caption" color="muted" style={{ width: 44, marginTop: -8 }}>
              {String(hours.from + i).padStart(2, "0")}:00
            </T>
            <View style={{ flex: 1, height: 1, backgroundColor: colors.divider }} />
          </View>
        ))}
        {items.map((m) => {
          const l = lanes[m.id] ?? { lane: 0, of: 1 };
          const colW = Math.max(0, w - 52) / l.of;
          return (
          <Pressable
            key={m.id}
            testID={`calendar-event-${m.id}`}
            onPress={() => onOpen(m.id)}
            style={{
              position: "absolute",
              left: 52 + l.lane * colW,
              width: colW - (l.of > 1 ? 4 : 0),
              top: top(m.start_time),
              height: Math.max(28, (m.duration_min / 60) * HOUR_H - 2),
              borderRadius: radius.sm + 2,
              backgroundColor: `${priorityColor(colors, m.priority)}22`,
              borderLeftWidth: 4,
              borderLeftColor: priorityColor(colors, m.priority),
              paddingHorizontal: space.sm,
              paddingVertical: 2,
              overflow: "hidden",
            }}
          >
            <T variant="label" numberOfLines={1}>
              {m.start_time} {m.customer.name}
            </T>
            <T variant="caption" numberOfLines={1} style={{ color: statusColor(colors, m.status) }}>
              {m.status_label} · {m.employee.name}
            </T>
          </Pressable>
          );
        })}
      </View>
    </ScrollView>
  );
}

function WeekAgenda({ start, items, today, onOpen }: { start: string; items: Meeting[]; today: string; onOpen: (id: string) => void }) {
  const { colors } = useTheme();
  return (
    <ScrollView contentContainerStyle={{ padding: space.lg, gap: space.sm, paddingBottom: space.xl }} testID="calendar-week-view">
      {Array.from({ length: 7 }, (_, i) => addDays(start, i)).map((d) => {
        const list = items.filter((m) => m.date === d);
        return (
          <View key={d} testID={`calendar-week-day-${d}`} style={{ flexDirection: "row", gap: space.md, padding: space.md, borderRadius: radius.md, backgroundColor: d === today ? colors.brandTertiary : colors.surfaceSecondary, borderWidth: 1, borderColor: colors.border }}>
            <View style={{ width: 64 }}>
              <T variant="bodyStrong">{dayLabel(d)}</T>
              <T variant="caption" color="muted">
                {list.length} {list.length === 1 ? "visit" : "visits"}
              </T>
            </View>
            <View style={{ flex: 1, gap: space.xs, minWidth: 0 }}>
              {list.length === 0 ? <T color="muted">—</T> : null}
              {list.map((m) => (
                <Pressable key={m.id} onPress={() => onOpen(m.id)} testID={`calendar-week-event-${m.id}`} style={{ flexDirection: "row", alignItems: "center", gap: space.sm }}>
                  <View style={{ width: 8, height: 8, borderRadius: 4, backgroundColor: priorityColor(colors, m.priority) }} />
                  <T variant="caption" numberOfLines={1} style={{ flex: 1 }}>
                    {m.start_time} {m.customer.name}
                  </T>
                  <T variant="label" style={{ color: statusColor(colors, m.status) }}>
                    {m.status_label}
                  </T>
                </Pressable>
              ))}
            </View>
          </View>
        );
      })}
    </ScrollView>
  );
}

export default function Visits() {
  const router = useRouter();
  const { user, capabilities } = useSession();
  const { colors } = useTheme();
  const manager = capabilities.view_people;
  const [mode, setMode] = useState<View3>("list");
  const [cal, setCal] = useState<"day" | "week">("day");
  const [date, setDate] = useState<string | null>(null);
  const [employee, setEmployee] = useState<string>("");
  const meta = useQuery({ queryKey: ["customers-meta"], queryFn: () => api<{ employees: { id: string; name: string }[] }>("/customers/meta"), enabled: manager });
  const base = useQuery({ queryKey: ["meetings-today"], queryFn: () => api<{ today: string }>(`/meetings?status=none`) });
  const today = base.data?.today ?? null;
  const day = date ?? today;
  const range = mode === "calendar" && cal === "week" && day ? { from: weekStart(day), to: addDays(weekStart(day), 6) } : { from: day, to: day };
  const q = useQuery({
    queryKey: ["meetings", range.from, range.to, employee],
    enabled: !!day,
    queryFn: () => api<{ items: Meeting[]; today: string }>(`/meetings?from=${range.from}&to=${range.to}${employee ? `&employee=${employee}` : ""}`),
    refetchInterval: 30000,
  });
  const items = q.data?.items ?? [];
  const markers = items.filter((m) => m.site.lat != null).map((m) => ({ id: m.id, lat: m.site.lat!, lng: m.site.lng!, label: `${m.start_time} ${m.customer.name}`, color: priorityColor(colors, m.priority) }));
  const step = mode === "calendar" && cal === "week" ? 7 : 1;
  const open = (id: string) => router.push(`/meeting/${id}`);

  return (
    <View style={{ flex: 1, backgroundColor: colors.surface }} testID="visits-screen">
      <ScreenHeader
        title="Visits"
        subtitle={manager ? "Team meetings" : "Your meetings"}
        back={manager}
        right={
          <View style={{ flexDirection: "row", gap: space.sm }}>
            <IconButton icon="check-square" label="Follow-ups" onPress={() => router.push("/follow-ups")} testID="visits-follow-ups-button" />
            <IconButton icon="plus" label="Schedule meeting" onPress={() => router.push(employee ? `/meeting-form?employee=${employee}` : "/meeting-form")} testID="visits-schedule-button" />
          </View>
        }
      />
      <View style={{ height: 56, borderBottomWidth: 1, borderBottomColor: colors.divider }}>
        <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: space.sm, paddingHorizontal: space.lg, alignItems: "center" }}>
          <Chip label="List" selected={mode === "list"} onPress={() => setMode("list")} testID="visits-view-list" />
          <Chip label="Calendar" selected={mode === "calendar"} onPress={() => setMode("calendar")} testID="visits-view-calendar" />
          <Chip label="Map" selected={mode === "map"} onPress={() => setMode("map")} testID="visits-view-map" />
        </ScrollView>
      </View>
      <View style={{ paddingHorizontal: space.lg, paddingVertical: space.sm, gap: space.sm, borderBottomWidth: 1, borderBottomColor: colors.divider }}>
        <View style={{ flexDirection: "row", alignItems: "center", gap: space.sm }}>
          <IconButton icon="chevron-left" label="Previous" onPress={() => day && setDate(addDays(day, -step))} testID="visits-prev-date" />
          <Pressable onPress={() => setDate(null)} style={{ flex: 1, alignItems: "center" }} testID="visits-date-label">
            <T variant="heading">{day ? (step === 7 ? `Week of ${dayLabel(range.from!)}` : dayLabel(day, today ?? undefined)) : "…"}</T>
            <T variant="caption" color="muted">
              {items.length} {items.length === 1 ? "meeting" : "meetings"}
              {day !== today ? " · tap for today" : ""}
            </T>
          </Pressable>
          <IconButton icon="chevron-right" label="Next" onPress={() => day && setDate(addDays(day, step))} testID="visits-next-date" />
        </View>
        {mode === "calendar" ? (
          <View style={{ flexDirection: "row", justifyContent: "center", gap: space.sm }}>
            <Chip label="Day" selected={cal === "day"} onPress={() => setCal("day")} testID="visits-calendar-day" />
            <Chip label="Week" selected={cal === "week"} onPress={() => setCal("week")} testID="visits-calendar-week" />
          </View>
        ) : null}
        {manager ? (
          <SelectField
            label="Employee"
            placeholder="Everyone in my team"
            options={[{ value: "", label: "Everyone in my team" }, ...(meta.data?.employees ?? []).map((e) => ({ value: e.id, label: e.name }))]}
            value={[employee]}
            onChange={(v) => setEmployee(v[0] ?? "")}
            testID="visits-employee-filter"
          />
        ) : null}
        <SyncBanner />
      </View>
      {q.isLoading || !day ? (
        <View style={{ padding: space.lg, gap: space.sm }}>
          <Skeleton height={96} />
          <Skeleton height={96} />
        </View>
      ) : q.error ? (
        <ErrorState message={(q.error as Error).message} onRetry={() => q.refetch()} />
      ) : mode === "list" ? (
        <FlatList
          data={items}
          keyExtractor={(m) => m.id}
          contentContainerStyle={{ padding: space.lg, gap: space.sm, paddingBottom: space.xl }}
          refreshControl={<RefreshControl refreshing={q.isRefetching} onRefresh={() => { q.refetch(); }} tintColor={colors.brandPrimary} />}
          ListEmptyComponent={<EmptyState icon="calendar" title="No meetings" body={manager ? "Scheduled visits for your team appear here." : "Your visits will appear here"} testID="visits-empty" />}
          renderItem={({ item }) => <MeetingCard m={item} actions={item.employee.id === user.id} />}
          testID="visits-list"
        />
      ) : mode === "calendar" ? (
        cal === "day" ? <DayGrid items={items} onOpen={open} /> : <WeekAgenda start={range.from!} items={items} today={today!} onOpen={open} />
      ) : (
        <View style={{ flex: 1 }}>
          <View style={{ flex: 1 }}>
            <MapView markers={markers} fitKey={`${day}-${employee}-${markers.length}`} onMarkerPress={open} testID="visits-map" />
          </View>
          <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ flexGrow: 0 }} contentContainerStyle={{ gap: space.sm, padding: space.md }}>
            {items.map((m) => (
              <Pressable key={m.id} onPress={() => open(m.id)} testID={`visits-map-item-${m.id}`} style={{ width: 200, padding: space.md, gap: 4, borderRadius: radius.md, backgroundColor: colors.surfaceSecondary, borderWidth: 1, borderColor: colors.border }}>
                <T variant="bodyStrong" numberOfLines={1}>
                  {m.start_time} {m.customer.name}
                </T>
                <Pill label={m.status_label} color={statusColor(colors, m.status)} />
              </Pressable>
            ))}
          </ScrollView>
        </View>
      )}
    </View>
  );
}
