// Employee answer to an urgent assignment: Accept / "Can't take it" (with reason).
import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { View } from "react-native";

import { api } from "@/src/api";
import { NOTIF_KEY } from "@/src/notifications";
import { useToast } from "@/src/toast";
import { Banner, Button, Input, Sheet, space } from "@/src/ui";

export function UrgentResponse({ meetingId, compact, onDeclined }: { meetingId: string; compact?: boolean; onDeclined?: () => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const [busy, setBusy] = useState<string | null>(null);
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  const done = (declined: boolean) => {
    qc.invalidateQueries({ queryKey: NOTIF_KEY });
    // after declining the visit leaves this employee's scope: drop it instead of refetching (would 403)
    if (declined) qc.removeQueries({ queryKey: ["meeting", meetingId] });
    else qc.invalidateQueries({ queryKey: ["meeting", meetingId] });
    qc.invalidateQueries({ queryKey: ["meetings"] });
    qc.invalidateQueries({ queryKey: ["plan"] });
  };
  const call = async (k: string, path: string, body?: object) => {
    setBusy(k);
    setError(null);
    try {
      await api(`/meetings/${meetingId}/urgent/${path}`, { method: "POST", body });
      toast(k === "accept" ? "Urgent visit accepted" : "Sent back to your manager");
      setOpen(false);
      if (k !== "accept") onDeclined?.();
      done(k !== "accept");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong");
    } finally {
      setBusy(null);
    }
  };
  const size = compact ? { compact: true } : {};
  return (
    <View style={{ gap: space.sm }}>
      {error && !open ? <Banner message={error} testID={`urgent-error-${meetingId}`} /> : null}
      <View style={{ flexDirection: "row", gap: space.sm }}>
        <Button {...size} label="Accept" icon="check" loading={busy === "accept"} disabled={!!busy} onPress={() => call("accept", "accept")} testID={`urgent-accept-${meetingId}`} style={{ flex: 1 }} />
        <Button {...size} label="Can't take it" variant="outline" disabled={!!busy} onPress={() => setOpen(true)} testID={`urgent-decline-${meetingId}`} style={{ flex: 1 }} />
      </View>
      <Sheet visible={open} onClose={() => setOpen(false)} title="Can't take it" testID="urgent-decline-sheet">
        <View style={{ gap: space.md }}>
          {error ? <Banner message={error} /> : null}
          <Input label="Reason" value={reason} onChangeText={setReason} placeholder="e.g. Vehicle breakdown" testID="urgent-decline-reason-input" />
          <Button label="Send to my manager" variant="danger" disabled={!reason.trim()} loading={busy === "decline"} onPress={() => call("decline", "decline", { reason })} testID="urgent-decline-confirm" />
        </View>
      </Sheet>
    </View>
  );
}
