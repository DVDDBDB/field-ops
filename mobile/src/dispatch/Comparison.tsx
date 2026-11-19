// "Previous vs revised" comparison for an urgent insertion / reassignment.
import { View } from "react-native";

import { useTheme } from "@/src/theme";
import { Banner, radius, space, T } from "@/src/ui";

type Side = { km: number; drive_min: number; day_end: string; stops: { meeting_id: string; customer: string; eta: string; fixed_start: string | null; changed?: boolean; new?: boolean }[] };
export type Preview = {
  employee: { id: string; name: string };
  date: string;
  is_today: boolean;
  origin_note: string;
  stale: boolean;
  route_error: string | null;
  previous: Side | null;
  revised: Side | null;
  conflicts: string[];
  position: number;
};

function Column({ title, side, testID }: { title: string; side: Side; testID: string }) {
  const { colors } = useTheme();
  return (
    <View style={{ flex: 1, minWidth: 0, gap: space.xs }} testID={testID}>
      <T variant="label" color="onSurfaceTertiary">{title}</T>
      <T variant="caption" color="onSurfaceSecondary">{side.km} km · {side.drive_min} min drive</T>
      <T variant="caption" color="onSurfaceSecondary">Day ends {side.day_end}</T>
      {side.stops.map((s, i) => (
        <View key={s.meeting_id} style={{ padding: 6, borderRadius: radius.sm, backgroundColor: s.new ? colors.error : s.changed ? colors.brandTertiary : colors.surfaceSecondary }}>
          <T variant="caption" numberOfLines={1} style={s.new ? { color: colors.onError } : undefined}>{i + 1}. {s.customer}</T>
          <T variant="caption" style={s.new ? { color: colors.onError } : undefined} color={s.new ? undefined : s.changed ? "onSurface" : "muted"}>
            ETA {s.eta}{s.fixed_start ? ` · Fixed ${s.fixed_start}` : ""}{s.changed && !s.new ? " · changed" : ""}
          </T>
        </View>
      ))}
    </View>
  );
}

export function Comparison({ p }: { p: Preview }) {
  return (
    <View style={{ gap: space.md }} testID="dispatch-comparison">
      <T variant="caption" color={p.stale ? "warning" : "muted"} testID="dispatch-origin-note">{p.origin_note}</T>
      {p.route_error ? <Banner tone="warning" message={p.route_error} testID="dispatch-comparison-unavailable" /> : null}
      {p.previous && p.revised ? (
        <View style={{ flexDirection: "row", gap: space.sm }}>
          <Column title="Previous" side={p.previous} testID="dispatch-previous" />
          <Column title="Revised" side={p.revised} testID="dispatch-revised" />
        </View>
      ) : (
        <T color="onSurfaceSecondary" testID="dispatch-position-note">The urgent stop goes {p.position === 1 ? "first" : `at position ${p.position}`} among {p.employee.name}&apos;s remaining stops.</T>
      )}
      {p.conflicts.map((c, i) => (
        <Banner key={i} message={c} testID={`dispatch-conflict-${i}`} />
      ))}
    </View>
  );
}
