// "Fill with AI" for visit reports: Whisper transcript + Claude draft, transcript view and follow-up suggestions.
import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Pressable, View } from "react-native";

import { api } from "@/src/api";
import { useTheme } from "@/src/theme";
import { useToast } from "@/src/toast";
import { Banner, Button, Card, radius, SectionTitle, space, T } from "@/src/ui";
import { AiFill as AiFillData, MeetingDetail } from "@/src/visits/types";

export type AiFields = { notes: string; work_completed: string; requirements: string; outcome: string | null };

export function AiDraftBadge({ visible, onConfirm, testID }: { visible: boolean; onConfirm: () => void; testID: string }) {
  const { colors } = useTheme();
  if (!visible) return null;
  return (
    <View style={{ flexDirection: "row", alignItems: "center", gap: space.sm }}>
      <View testID={testID} style={{ paddingHorizontal: 8, paddingVertical: 2, borderRadius: radius.sm, backgroundColor: colors.warning }}>
        <T variant="caption" style={{ color: colors.onWarning, fontWeight: "700" }}>AI draft</T>
      </View>
      <Pressable onPress={onConfirm} testID={`${testID}-confirm`} hitSlop={8} style={{ minHeight: 44, minWidth: 64, justifyContent: "center", paddingHorizontal: 8 }}>
        <T variant="caption" color="brandPrimary">Confirm</T>
      </Pressable>
    </View>
  );
}

export function AiFillPanel({ m, typed, onFilled }: { m: MeetingDetail; typed: string; onFilled: (f: AiFields) => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const { colors } = useTheme();
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [data, setData] = useState<AiFillData | null>(m.ai_fill);
  const [sBusy, setSBusy] = useState<string | null>(null);
  const hasVoice = m.files.some((f) => f.kind === "voice");
  const ready = hasVoice || !!typed.trim();

  const fill = async () => {
    setBusy(true);
    setError(null);
    try {
      const r = await api<AiFillData>(`/meetings/${m.id}/ai-fill`, { method: "POST", body: { notes: typed } });
      setData(r);
      if (r.fields) onFilled(r.fields);
      setNote("AI draft ready. Review each field before you submit.");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Couldn't process the recording. You can still type the report.");
    } finally {
      setBusy(false);
    }
  };
  const act = async (sid: string, kind: "add" | "dismiss") => {
    setSBusy(sid + kind);
    setError(null);
    try {
      const r = await api<{ ai_fill: AiFillData }>(`/meetings/${m.id}/ai-suggestions/${sid}/${kind}`, { method: "POST", body: kind === "add" ? {} : undefined });
      setData(r.ai_fill);
      if (kind === "add") {
        toast("Follow-up added");
        qc.invalidateQueries({ queryKey: ["follow-ups"] });
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong");
    } finally {
      setSBusy(null);
    }
  };

  return (
    <Card style={{ gap: space.md }} testID="ai-fill-panel">
      <Button label="Fill with AI" icon="cpu" variant="secondary" loading={busy} disabled={!ready || busy} onPress={fill} testID="ai-fill-button" />
      {!ready ? <T variant="caption" color="muted" testID="ai-fill-hint">Record or type something first</T> : <T variant="caption" color="muted">Uses your voice notes and the notes typed above. Nothing is submitted.</T>}
      {error ? <Banner message={error} testID="ai-fill-error" /> : null}
      {note && !error ? <T variant="caption" color="success" testID="ai-fill-ready">{note}</T> : null}
      {data?.warnings.map((w, i) => (<Banner key={i} tone="warning" message={w} testID={`ai-fill-warning-${i}`} />))}
      {data?.transcript ? (
        <View style={{ gap: space.xs }} testID="ai-transcript">
          <SectionTitle>Transcript</SectionTitle>
          <T color="onSurfaceSecondary" testID="ai-transcript-text">{data.transcript}</T>
        </View>
      ) : null}
      {data && (data.suggestions.length || data.added.length) ? (
        <View style={{ gap: space.sm }} testID="ai-suggestions">
          <SectionTitle>Suggested follow-ups</SectionTitle>
          {data.suggestions.map((s) => (
            <View key={s.id} testID={`ai-suggestion-${s.id}`} style={{ padding: space.md, gap: 4, borderRadius: radius.md, borderWidth: 1, borderColor: colors.border }}>
              <T variant="bodyStrong">{s.title}</T>
              <T variant="caption" color="onSurfaceSecondary">{s.date} · {s.time} · {s.responsible?.name}</T>
              {s.remarks ? <T variant="caption" color="muted">{s.remarks}</T> : null}
              <View style={{ flexDirection: "row", gap: space.sm }}>
                <Button label="Add" compact loading={sBusy === s.id + "add"} onPress={() => act(s.id, "add")} testID={`ai-suggestion-add-${s.id}`} style={{ flex: 1 }} />
                <Button label="Dismiss" compact variant="outline" loading={sBusy === s.id + "dismiss"} onPress={() => act(s.id, "dismiss")} testID={`ai-suggestion-dismiss-${s.id}`} style={{ flex: 1 }} />
              </View>
            </View>
          ))}
          {data.added.map((s) => (<T key={s.id} variant="caption" color="success">Added: {s.title} · {s.date} {s.time}</T>))}
        </View>
      ) : null}
    </Card>
  );
}
