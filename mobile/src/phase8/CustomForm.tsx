import { useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { PanResponder, Platform, Pressable, ScrollView, Switch, View } from "react-native";
import Svg, { Path } from "react-native-svg";
import { captureRef } from "react-native-view-shot";

import { api } from "@/src/api";
import { DateField } from "@/src/pickers";
import { useTheme } from "@/src/theme";
import { Banner, Button, Chip, Input, radius, SectionTitle, space, T } from "@/src/ui";
import { PhotoPickerSheet } from "@/src/visits/attachments";
import { LOCAL_FILE_PREFIX, newClientId, runVisitAction } from "@/src/visits/queue";

export type Field = { id: string; label: string; type: string; required: boolean; options: string[] };
export type FormDef = { id: string; name: string; version: number; fields: Field[] };
export type Answers = Record<string, unknown>;

export function useMeetingForm(meetingId: string) {
  return useQuery({ queryKey: ["meeting-form", meetingId], queryFn: () => api<{ form: FormDef | null; answers: Answers; submitted: boolean }>(`/meetings/${meetingId}/form`) });
}

/** Client check mirrors the server rule (REQ-369) so the user sees "Fill in <label>" before sending. */
export function missingRequired(form: FormDef | null | undefined, a: Answers): string | null {
  for (const f of form?.fields ?? []) {
    const v = a[f.id];
    const empty = v == null || v === "" || (Array.isArray(v) && !v.length) || (f.type === "checkbox" && v === false);
    if (f.required && empty) return `Fill in ${f.label}`;
  }
  return null;
}

/** Photo/signature answers go through the visit offline queue (REQ-372): uploaded now if online, otherwise on reconnect.
 * The answer holds "local:<client id>" and the queue swaps in the server file id before sending the report. */
async function queueFormFile(meetingId: string, file: { uri: string; name: string; mimeType: string }) {
  const id = newClientId();
  const r = await runVisitAction({ id, kind: "file", meetingId, file: { ...file, kind: "photo", ownerType: "meeting", ownerId: meetingId } });
  return { answer: `${LOCAL_FILE_PREFIX}${id}`, queued: r === "queued" };
}

function SignaturePad({ meetingId, value, onChange, testID }: { meetingId: string; value: unknown; onChange: (v: string | null) => void; testID: string }) {
  const { colors } = useTheme();
  const ref = useRef<any>(null);
  const [paths, setPaths] = useState<string[]>([]);
  const cur = useRef("");
  const [, force] = useState(0);
  const [busy, setBusy] = useState(false);
  const [queued, setQueued] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const pan = useRef(
    PanResponder.create({
      onStartShouldSetPanResponder: () => true,
      onMoveShouldSetPanResponder: () => true,
      onPanResponderGrant: (e) => {
        cur.current = `M${e.nativeEvent.locationX.toFixed(1)},${e.nativeEvent.locationY.toFixed(1)}`;
        force((n) => n + 1);
      },
      onPanResponderMove: (e) => {
        cur.current += ` L${e.nativeEvent.locationX.toFixed(1)},${e.nativeEvent.locationY.toFixed(1)}`;
        force((n) => n + 1);
      },
      onPanResponderRelease: () => {
        const p = cur.current;
        cur.current = "";
        setPaths((x) => [...x, p]);
      },
    }),
  ).current;
  const save = async () => {
    setBusy(true);
    setErr(null);
    try {
      const uri = await captureRef(ref, { format: "png", quality: 0.9, result: "tmpfile" });
      const r = await queueFormFile(meetingId, { uri, name: `signature-${Date.now()}.png`, mimeType: "image/png" });
      onChange(r.answer);
      setQueued(r.queued);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Could not save the signature");
    } finally {
      setBusy(false);
    }
  };
  if (value)
    return (
      <View style={{ flexDirection: "row", alignItems: "center", gap: space.sm }} testID={`${testID}-saved`}>
        <T color="success" style={{ flex: 1 }}>{queued ? "Signature saved · uploads when online" : "Signature saved"}</T>
        <Button label="Redo" variant="ghost" compact onPress={() => { onChange(null); setPaths([]); }} testID={`${testID}-redo`} />
      </View>
    );
  return (
    <View style={{ gap: space.sm }}>
      <View ref={ref} collapsable={false} {...pan.panHandlers} testID={testID} style={{ height: 160, borderRadius: radius.md, borderWidth: 1, borderColor: colors.borderStrong, backgroundColor: "#FFFFFF" }}>
        <Svg width="100%" height="100%">
          {[...paths, cur.current].filter(Boolean).map((d, i) => (
            <Path key={i} d={d} stroke="#111111" strokeWidth={2.5} fill="none" strokeLinecap="round" strokeLinejoin="round" />
          ))}
        </Svg>
      </View>
      {err ? <T color="error">{err}</T> : null}
      <View style={{ flexDirection: "row", gap: space.sm }}>
        <Button label="Clear" variant="outline" compact style={{ flex: 1 }} onPress={() => setPaths([])} testID={`${testID}-clear`} />
        <Button label="Save signature" compact style={{ flex: 1 }} loading={busy} disabled={!paths.length} onPress={save} testID={`${testID}-save`} />
      </View>
    </View>
  );
}

/** Renders the meeting's task-type form (REQ-367/368). Photos & signatures are stored in object storage; the answer is the file id. */
export function CustomFormFields({ form, meetingId, answers, onChange }: { form: FormDef; meetingId: string; answers: Answers; onChange: (a: Answers) => void }) {
  const { colors } = useTheme();
  const [photoFor, setPhotoFor] = useState<string | null>(null);
  const hasSignature = form.fields.some((f) => f.type === "signature");
  useEffect(() => {
    // web: view-shot loads html2canvas-pro lazily; fetch it now so signing still works if the signal drops later
    if (Platform.OS === "web" && hasSignature) import("html2canvas-pro").catch(() => undefined);
  }, [hasSignature]);
  const [queuedIds, setQueuedIds] = useState<string[]>([]);
  const [err, setErr] = useState<string | null>(null);
  const set = (id: string, v: unknown) => onChange({ ...answers, [id]: v });
  return (
    <View style={{ gap: space.md }} testID="custom-form">
      <SectionTitle>{`${form.name} · v${form.version}`}</SectionTitle>
      {err ? <Banner message={err} /> : null}
      {form.fields.map((f) => {
        const label = f.label + (f.required ? " *" : "");
        const tid = `custom-field-${f.id}`;
        const v = answers[f.id];
        if (f.type === "short_text" || f.type === "long_text" || f.type === "number")
          return (
            <Input key={f.id} label={label} value={v == null ? "" : String(v)} onChangeText={(t) => set(f.id, t)} multiline={f.type === "long_text"} keyboardType={f.type === "number" ? "decimal-pad" : "default"} testID={tid} />
          );
        if (f.type === "date") return <DateField key={f.id} label={label} value={(v as string) ?? ""} onChange={(d) => set(f.id, d)} testID={tid} />;
        if (f.type === "checkbox")
          return (
            <View key={f.id} style={{ flexDirection: "row", alignItems: "center", gap: space.md }}>
              <T style={{ flex: 1 }}>{label}</T>
              <Switch value={!!v} onValueChange={(b) => set(f.id, b)} trackColor={{ true: colors.brandPrimary, false: colors.border }} testID={tid} />
            </View>
          );
        if (f.type === "dropdown" || f.type === "multi_select") {
          const arr = (Array.isArray(v) ? v : []) as string[];
          return (
            <View key={f.id} style={{ gap: space.xs }}>
              <T variant="label" color="onSurfaceTertiary">{label}</T>
              <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: space.sm }} keyboardShouldPersistTaps="handled">
                {f.options.map((o) => (
                  <Chip
                    key={o}
                    label={o}
                    selected={f.type === "dropdown" ? v === o : arr.includes(o)}
                    onPress={() => set(f.id, f.type === "dropdown" ? o : arr.includes(o) ? arr.filter((x) => x !== o) : [...arr, o])}
                    testID={`${tid}-${o.replace(/\W+/g, "-").toLowerCase()}`}
                  />
                ))}
              </ScrollView>
            </View>
          );
        }
        if (f.type === "photo")
          return (
            <View key={f.id} style={{ gap: space.xs }}>
              <T variant="label" color="onSurfaceTertiary">{label}</T>
              <Pressable onPress={() => setPhotoFor(f.id)} testID={tid} style={({ pressed }) => ({ padding: space.md, borderRadius: radius.md, borderWidth: 1, borderColor: colors.border, backgroundColor: colors.surfaceSecondary, opacity: pressed ? 0.7 : 1 })}>
                <T color={v ? "success" : "brandPrimary"}>{v ? (queuedIds.includes(f.id) ? "Photo saved · uploads when online" : "Photo attached · tap to replace") : "Add photo"}</T>
              </Pressable>
            </View>
          );
        if (f.type === "signature")
          return (
            <View key={f.id} style={{ gap: space.xs }}>
              <T variant="label" color="onSurfaceTertiary">{label}</T>
              <SignaturePad meetingId={meetingId} value={v} onChange={(id) => set(f.id, id)} testID={tid} />
            </View>
          );
        return null;
      })}
      <PhotoPickerSheet
        visible={!!photoFor}
        onClose={() => setPhotoFor(null)}
        onPicked={async (file) => {
          const id = photoFor;
          setErr(null);
          try {
            const r = await queueFormFile(meetingId, file);
            if (id) {
              set(id, r.answer);
              setQueuedIds((q) => (r.queued ? [...q, id] : q.filter((x) => x !== id)));
            }
          } catch (e) {
            setErr(e instanceof Error ? e.message : "Upload failed");
          }
        }}
      />
    </View>
  );
}
