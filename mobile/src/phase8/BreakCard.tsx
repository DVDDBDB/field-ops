import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { View } from "react-native";

import { api } from "@/src/api";
import { useTracking } from "@/src/tracking/provider";
import { Badge, Button, Card, Chip, space, T } from "@/src/ui";

type BreakState = { on_break: boolean; kind: string | null; since: string | null; break_minutes: number; max_break_min: number };

/** REQ-349..352: start/end Lunch, Tea or Other breaks while checked in. */
export function BreakCard() {
  const { day } = useTracking();
  const checkedIn = !!day?.attendance && !day.attendance.check_out;
  const q = useQuery({ queryKey: ["break"], queryFn: () => api<BreakState>("/attendance/break"), enabled: checkedIn, refetchInterval: 60_000 });
  const [kind, setKind] = useState("Lunch");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  if (!checkedIn || !q.data) return null;
  const b = q.data;
  const act = async (path: string, body?: object) => {
    setBusy(true);
    setErr(null);
    try {
      await api(`/attendance/break/${path}`, { method: "POST", body });
      q.refetch();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  };
  return (
    <Card style={{ gap: space.sm }} testID="break-card">
      <View style={{ flexDirection: "row", alignItems: "center", gap: space.sm }}>
        <T variant="bodyStrong" style={{ flex: 1 }}>{b.on_break ? `On ${b.kind} break since ${b.since}` : "Breaks"}</T>
        <Badge label={`${b.break_minutes} / ${b.max_break_min} min`} tone={b.break_minutes > b.max_break_min ? "warning" : "neutral"} testID="break-minutes" />
      </View>
      {err ? <T color="error" testID="break-error">{err}</T> : null}
      {b.on_break ? (
        <Button label="End break" icon="play" loading={busy} onPress={() => act("end")} testID="break-end-button" />
      ) : (
        <>
          <View style={{ flexDirection: "row", gap: space.sm }}>
            {["Lunch", "Tea", "Other"].map((k) => (
              <Chip key={k} label={k} selected={kind === k} onPress={() => setKind(k)} testID={`break-kind-${k.toLowerCase()}`} />
            ))}
          </View>
          <Button label="Start break" icon="coffee" variant="outline" loading={busy} onPress={() => act("start", { kind })} testID="break-start-button" />
        </>
      )}
    </Card>
  );
}
