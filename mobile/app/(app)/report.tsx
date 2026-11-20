import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useLocalSearchParams, useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { ScrollView, View } from "react-native";
import { KeyboardAwareScrollView } from "react-native-keyboard-controller";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { api } from "@/src/api";
import { storage } from "@/src/utils/storage";
import { DateField, TimeField, useCompanyNow } from "@/src/pickers";
import { useSession } from "@/src/auth";
import { useTheme } from "@/src/theme";
import { useToast } from "@/src/toast";
import { Banner, Button, Chip, Input, ScreenHeader, SectionTitle, space, T } from "@/src/ui";
import { AiDraftBadge, AiFields, AiFillPanel } from "@/src/assist/AiFill";
import { addFile, Attachments, PhotoPickerSheet, pickDocument, VoiceRecorder } from "@/src/visits/attachments";
import { SyncBanner } from "@/src/visits/components";
import { QueuedFile, runVisitAction } from "@/src/visits/queue";
import { MeetingDetail, OUTCOMES } from "@/src/visits/types";
import { Answers, CustomFormFields, missingRequired, useMeetingForm } from "@/src/phase8/CustomForm";

export const REPORT_REQUIRED = "Add notes and an outcome to complete this visit";

export default function ReportScreen() {
  const { meeting, edit } = useLocalSearchParams<{ meeting: string; edit?: string }>();
  const editing = edit === "1";
  const router = useRouter();
  const qc = useQueryClient();
  const toast = useToast();
  const insets = useSafeAreaInsets();
  const { colors } = useTheme();
  const { user, company } = useSession();
  const q = useQuery({ queryKey: ["meeting", meeting], queryFn: () => api<MeetingDetail>(`/meetings/${meeting}`) });
  const [f, setF] = useState({ notes: "", work_completed: "", requirements: "", outcome: "" });
  const now = useCompanyNow();
  const [fu, setFu] = useState({ date: "", time: "", remarks: "" });
  const [error, setError] = useState<string | null>(null);
  const [fileError, setFileError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [photoSheet, setPhotoSheet] = useState(false);
  const [loaded, setLoaded] = useState(false);
  const [ai, setAi] = useState<string[]>([]);
  const unflag = (k: string) => setAi((x) => x.filter((y) => y !== k));
  const onFilled = (r: AiFields) => {
    const keys = (["notes", "work_completed", "requirements"] as const).filter((k) => r[k]);
    setF((x) => ({ ...x, ...Object.fromEntries(keys.map((k) => [k, r[k]])), ...(r.outcome ? { outcome: r.outcome } : {}) }));
    setAi([...keys, ...(r.outcome ? ["outcome"] : [])]);
  };
  const m = q.data;
  const formQ = useMeetingForm(meeting);
  const [answers, setAnswers] = useState<Answers>({});
  const form = formQ.data && !formQ.data.submitted ? formQ.data.form : null;

  const draftKey = `report_draft_${meeting}`;
  useEffect(() => {
    if (!m || loaded) return;
    setLoaded(true);
    if (editing && m.report) {
      setF({ notes: m.report.notes, work_completed: m.report.work_completed, requirements: m.report.requirements, outcome: m.report.outcome });
      return;
    }
    if (m.report) return;
    // unsent work survives leaving the screen: local edits first, else the server-side AI draft
    storage.getItem(draftKey, null).then((raw) => {
      const saved = raw ? (JSON.parse(String(raw)) as { f: typeof f; ai: string[] }) : null;
      if (saved) {
        setF(saved.f);
        setAi(saved.ai);
      } else if (m.ai_fill?.fields) onFilled(m.ai_fill.fields);
    });
  }, [m, loaded, editing]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (!loaded || editing || m?.report) return;
    const t = setTimeout(() => {
      if (f.notes || f.work_completed || f.requirements || f.outcome) storage.setItem(draftKey, JSON.stringify({ f, ai }));
    }, 400);
    return () => clearTimeout(t);
  }, [f, ai, loaded, editing, m?.report, draftKey]);
  useEffect(() => {
    if (now.today) setFu((x) => ({ ...x, date: x.date || now.slotDate, time: x.time || now.nextSlot }));
  }, [now.today, now.nextSlot, now.slotDate]);

  const set = (k: keyof typeof f) => (v: string) => {
    unflag(k);
    setF((x) => ({ ...x, [k]: v }));
  };
  const attach = async (file: Omit<QueuedFile, "ownerType" | "ownerId">) => {
    setFileError(null);
    try {
      const r = await addFile({ ...file, ownerType: "meeting", ownerId: meeting }, meeting);
      if (r === "sent") qc.invalidateQueries({ queryKey: ["meeting", meeting] });
    } catch (e) {
      setFileError(e instanceof Error ? e.message : "Upload failed");
    }
  };

  const submit = async () => {
    setError(null);
    if (!f.notes.trim() || !f.outcome) return setError(REPORT_REQUIRED);
    const miss = !editing ? missingRequired(form, answers) : null;
    if (miss) return setError(miss);
    setBusy(true);
    try {
      if (editing) {
        const res = await api<MeetingDetail>(`/meetings/${meeting}/report`, { method: "PATCH", body: f });
        qc.setQueryData(["meeting", meeting], res);
        toast("Report updated");
      } else {
        const body: Record<string, unknown> = { ...f, ...(form ? { custom_answers: answers } : {}) };
        if (f.outcome === "follow_up_needed") {
          if (!/^\d{4}-\d{2}-\d{2}$/.test(fu.date) || !/^\d{2}:\d{2}$/.test(fu.time)) throw new Error("Add a follow-up date and time");
          body.follow_up = { ...fu, responsible_id: user.id };
        }
        const r = await runVisitAction({ kind: "report", meetingId: meeting, body });
        storage.removeItem(draftKey);
        toast(r === "queued" ? "Report saved on this device. It will sync when you're back online." : "Visit completed");
      }
      qc.invalidateQueries({ queryKey: ["meeting", meeting] });
      qc.invalidateQueries({ queryKey: ["meetings"] });
      qc.invalidateQueries({ queryKey: ["follow-ups"] });
      if (router.canGoBack()) router.back();
      else router.replace(`/meeting/${meeting}`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  };

  return (
    <View style={{ flex: 1, backgroundColor: colors.surface }} testID="report-screen">
      <ScreenHeader title={editing ? "Edit report" : "Visit report"} subtitle={m ? `${m.customer.name} · ${m.start_time}` : undefined} back />
      <KeyboardAwareScrollView bottomOffset={24} keyboardShouldPersistTaps="handled" contentContainerStyle={{ padding: space.lg, gap: space.lg, paddingBottom: insets.bottom + space.xl }}>
        <SyncBanner />
        {error ? <Banner message={error} testID="report-error-message" /> : null}
        <AiDraftBadge visible={ai.includes("notes")} onConfirm={() => unflag("notes")} testID="report-ai-badge-notes" />
        <Input label="Meeting notes" value={f.notes} onChangeText={set("notes")} multiline placeholder="What happened in the meeting?" testID="report-notes-input" />
        <View style={{ gap: space.xs }}>
          <T variant="label" color="onSurfaceTertiary">Outcome</T>
          <AiDraftBadge visible={ai.includes("outcome")} onConfirm={() => unflag("outcome")} testID="report-ai-badge-outcome" />
          <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: space.sm }} keyboardShouldPersistTaps="handled">
            {OUTCOMES.map((o) => (
              <Chip key={o.key} label={o.label} selected={f.outcome === o.key} onPress={() => set("outcome")(o.key)} testID={`report-outcome-${o.key}`} />
            ))}
          </ScrollView>
        </View>
        {f.outcome === "follow_up_needed" && !editing ? (
          <View style={{ gap: space.md, padding: space.md, borderRadius: 12, backgroundColor: colors.brandTertiary }} testID="report-follow-up-section">
            <T variant="bodyStrong">Follow-up for {user.name}</T>
            <View style={{ flexDirection: "row", gap: space.sm }}>
              <View style={{ flex: 1 }}>
                <DateField label="Date" value={fu.date} onChange={(v) => setFu({ ...fu, date: v })} minDate={now.today || undefined} testID="report-follow-up-date-input" />
              </View>
              <View style={{ flex: 1 }}>
                <TimeField label="Time" value={fu.time} onChange={(v) => setFu({ ...fu, time: v })} minTime={now.minTimeFor(fu.date)} testID="report-follow-up-time-input" />
              </View>
            </View>
            <Input label="Remarks" value={fu.remarks} onChangeText={(v) => setFu({ ...fu, remarks: v })} testID="report-follow-up-remarks-input" />
          </View>
        ) : null}
        {!editing && m && company.ai_features?.fill_ai !== false ? <AiFillPanel m={m} typed={f.notes} onFilled={onFilled} /> : null}
        <AiDraftBadge visible={ai.includes("work_completed")} onConfirm={() => unflag("work_completed")} testID="report-ai-badge-work" />
        <Input label="Work completed" value={f.work_completed} onChangeText={set("work_completed")} multiline testID="report-work-input" />
        <AiDraftBadge visible={ai.includes("requirements")} onConfirm={() => unflag("requirements")} testID="report-ai-badge-requirements" />
        <Input label="Customer requirements" value={f.requirements} onChangeText={set("requirements")} multiline testID="report-requirements-input" />
        {!editing && form ? <CustomFormFields form={form} meetingId={meeting} answers={answers} onChange={setAnswers} /> : null}
        {!editing ? (
          <View style={{ gap: space.md }}>
            <SectionTitle>Attachments</SectionTitle>
            {fileError ? <Banner message={fileError} testID="report-file-error" /> : null}
            {m ? <Attachments files={m.files} ownerId={m.id} testID="report-attachments" /> : null}
            <View style={{ flexDirection: "row", gap: space.sm }}>
              <Button label="Photo" variant="outline" icon="camera" onPress={() => setPhotoSheet(true)} testID="report-add-photo-button" style={{ flex: 1 }} />
              <Button
                label="Document"
                variant="outline"
                icon="paperclip"
                onPress={async () => {
                  const d = await pickDocument();
                  if (d) attach(d);
                }}
                testID="report-add-document-button"
                style={{ flex: 1 }}
              />
            </View>
            <VoiceRecorder onRecorded={attach} />
            <T variant="caption" color="muted">Photos up to 10 MB, documents up to 20 MB, voice notes up to 10 minutes.</T>
          </View>
        ) : null}
        <Button label={editing ? "Save changes" : "Complete visit"} icon="check" loading={busy} onPress={submit} testID="report-submit-button" />
      </KeyboardAwareScrollView>
      <PhotoPickerSheet visible={photoSheet} onClose={() => setPhotoSheet(false)} onPicked={attach} />
    </View>
  );
}
