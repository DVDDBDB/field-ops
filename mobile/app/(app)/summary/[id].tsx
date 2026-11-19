import { useQuery } from "@tanstack/react-query";
import { useLocalSearchParams } from "expo-router";
import { ScrollView, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { api } from "@/src/api";
import { useTheme } from "@/src/theme";
import { Card, ErrorState, ScreenHeader, SectionTitle, Skeleton, space, T } from "@/src/ui";

type Row = { employee: string; planned: number; completed: number; missed: number; pending_reports: number; km: number; hours_worked: string };
type Detail = {
  id: string;
  kind: string;
  kind_label: string;
  title: string;
  date: string;
  time: string;
  stats: Record<string, any>;
  rows: Row[];
  ai_text: string | null;
  ai_note: string | null;
};

const LABELS: [string, string][] = [
  ["completed", "Visits completed"],
  ["missed", "Missed"],
  ["pending_reports", "Pending reports"],
  ["planned", "Planned visits"],
  ["km", "Distance (GPS km)"],
  ["hours_worked", "Hours worked"],
  ["follow_ups_tomorrow", "Follow-ups due tomorrow"],
  ["open_alerts", "Open alerts"],
  ["overdue_follow_ups", "Overdue follow-ups"],
  ["km_per_completed_visit", "km per completed visit"],
];

export default function SummaryDetail() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const { colors } = useTheme();
  const insets = useSafeAreaInsets();
  const q = useQuery({ queryKey: ["summary", id], queryFn: () => api<Detail>(`/summaries/${id}`) });
  const d = q.data;
  return (
    <View style={{ flex: 1, backgroundColor: colors.surface }} testID="summary-detail-screen">
      <ScreenHeader title={d?.kind_label ?? "Summary"} subtitle={d ? `${d.date} · ${d.time}` : undefined} back />
      {q.isLoading ? (
        <View style={{ padding: space.lg, gap: space.sm }}>
          <Skeleton height={120} />
        </View>
      ) : q.error || !d ? (
        <ErrorState message={(q.error as Error)?.message ?? "Not found"} onRetry={() => q.refetch()} />
      ) : (
        <ScrollView contentContainerStyle={{ padding: space.lg, gap: space.lg, paddingBottom: insets.bottom + space.xl }}>
          <T variant="heading" testID="summary-title">
            {d.title}
          </T>
          <Card style={{ gap: space.sm }} testID="summary-stats">
            {LABELS.filter(([k]) => d.stats[k] !== undefined && d.stats[k] !== null).map(([k, label]) => (
              <View key={k} style={{ flexDirection: "row", justifyContent: "space-between" }}>
                <T color="onSurfaceSecondary">{label}</T>
                <T variant="bodyStrong" testID={`summary-stat-${k}`}>
                  {String(d.stats[k])}
                </T>
              </View>
            ))}
          </Card>
          {d.ai_text || d.ai_note ? (
            <View>
              <SectionTitle>{d.kind === "weekly" ? "AI narrative" : "AI briefing"}</SectionTitle>
              <Card>
                <T color={d.ai_text ? "onSurface" : "muted"} testID="summary-ai-text">
                  {d.ai_text ?? d.ai_note}
                </T>
              </Card>
            </View>
          ) : null}
          {d.stats.top?.length ? (
            <View>
              <SectionTitle>Top performers</SectionTitle>
              <Card style={{ gap: space.xs }}>
                {d.stats.top.map((t: { employee: string; completed: number }) => (
                  <T key={t.employee}>
                    {t.employee} — {t.completed} completed
                  </T>
                ))}
              </Card>
            </View>
          ) : null}
          {d.rows.length ? (
            <View testID="summary-rows">
              <SectionTitle>By employee</SectionTitle>
              <Card style={{ gap: space.sm }}>
                {d.rows.map((r) => (
                  <View key={r.employee} style={{ gap: 2 }}>
                    <T variant="bodyStrong">{r.employee}</T>
                    <T variant="caption" color="muted">
                      {r.completed} done · {r.missed} missed · {r.pending_reports} pending · {r.km} km · {r.hours_worked}
                    </T>
                  </View>
                ))}
              </Card>
            </View>
          ) : null}
        </ScrollView>
      )}
    </View>
  );
}
