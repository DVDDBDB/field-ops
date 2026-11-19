// Photos (camera/gallery), documents and voice notes for reports and customers.
import { AudioModule, RecordingPresets, setAudioModeAsync, useAudioPlayer, useAudioPlayerStatus, useAudioRecorder, useAudioRecorderState } from "expo-audio";
import Feather from "@react-native-vector-icons/feather";
import * as DocumentPicker from "expo-document-picker";
import { Image } from "expo-image";
import * as ImagePicker from "expo-image-picker";
import { useEffect, useRef, useState } from "react";
import { Linking, Modal, Platform, Pressable, ScrollView, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { absUrl } from "@/src/api";
import { useTheme } from "@/src/theme";
import { Banner, Button, Icon, radius, Sheet, space, T } from "@/src/ui";
import { QueuedFile, runVisitAction, useVisitQueue } from "@/src/visits/queue";
import { FileItem } from "@/src/visits/types";

const MB = 1024 * 1024;
export const LIMITS = { photo: 10 * MB, document: 20 * MB };
export const TOO_LARGE = "File too large";
export const VOICE_LIMIT = "Recording limit is 10 minutes";

async function sizeOf(uri: string, known?: number | null): Promise<number | undefined> {
  if (known) return known;
  if (Platform.OS === "web") {
    try {
      return (await (await fetch(uri)).blob()).size;
    } catch {
      return undefined;
    }
  }
  return undefined;
}

export function openFile(f: FileItem) {
  Linking.openURL(absUrl(f.url));
}

/** Upload (or queue) one file for an owner. Throws "File too large" before uploading when the size is known. */
export async function addFile(file: QueuedFile, meetingId = "") {
  if (file.kind !== "voice") {
    const size = await sizeOf(file.uri, file.size);
    if (size && size > LIMITS[file.kind]) throw new Error(TOO_LARGE);
  }
  return runVisitAction({ kind: "file", meetingId, file });
}

// ---------------- Pickers ----------------
export function PhotoPickerSheet({ visible, onClose, onPicked }: { visible: boolean; onClose: () => void; onPicked: (f: Omit<QueuedFile, "ownerType" | "ownerId">) => void }) {
  const [blocked, setBlocked] = useState<string | null>(null);
  const pick = async (camera: boolean) => {
    setBlocked(null);
    if (camera) {
      let perm = await ImagePicker.getCameraPermissionsAsync();
      if (!perm.granted && perm.canAskAgain) perm = await ImagePicker.requestCameraPermissionsAsync();
      if (!perm.granted) {
        setBlocked("Camera access is off. You can still choose photos from your gallery.");
        return;
      }
    }
    const opts: ImagePicker.ImagePickerOptions = { mediaTypes: ["images"], quality: 0.7, exif: false };
    const res = camera ? await ImagePicker.launchCameraAsync(opts) : await ImagePicker.launchImageLibraryAsync(opts);
    if (res.canceled || !res.assets?.length) return;
    const a = res.assets[0];
    const ext = (a.mimeType ?? "image/jpeg").split("/")[1]?.replace("jpeg", "jpg") ?? "jpg";
    onClose();
    onPicked({ uri: a.uri, name: a.fileName ?? `photo-${Date.now()}.${ext}`, mimeType: a.mimeType ?? "image/jpeg", kind: "photo", size: a.fileSize ?? undefined });
  };
  return (
    <Sheet visible={visible} onClose={onClose} title="Add a photo" testID="photo-picker-sheet">
      <View style={{ gap: space.md }}>
        <T color="muted">Photos are attached to this visit report so your manager can see the site.</T>
        {blocked ? <Banner tone="warning" message={blocked} testID="camera-blocked-message" /> : null}
        {blocked && Platform.OS !== "web" ? <Button label="Open Settings" variant="outline" icon="settings" onPress={() => Linking.openSettings()} testID="camera-open-settings-button" /> : null}
        {Platform.OS !== "web" ? <Button label="Take photo" icon="camera" onPress={() => pick(true)} testID="photo-camera-button" /> : null}
        <Button label="Choose from gallery" variant={Platform.OS === "web" ? "primary" : "outline"} icon="image" onPress={() => pick(false)} testID="photo-gallery-button" />
      </View>
    </Sheet>
  );
}

export async function pickDocument(): Promise<Omit<QueuedFile, "ownerType" | "ownerId"> | null> {
  const res = await DocumentPicker.getDocumentAsync({ type: "*/*", copyToCacheDirectory: true, multiple: false });
  if (res.canceled || !res.assets?.length) return null;
  const a = res.assets[0];
  return { uri: a.uri, name: a.name, mimeType: a.mimeType ?? "application/octet-stream", kind: "document", size: a.size ?? undefined };
}

// ---------------- Voice ----------------
export function VoiceRecorder({ onRecorded, testID = "voice-recorder" }: { onRecorded: (f: Omit<QueuedFile, "ownerType" | "ownerId">) => void; testID?: string }) {
  const recorder = useAudioRecorder(RecordingPresets.HIGH_QUALITY);
  const state = useAudioRecorderState(recorder, 250);
  const [error, setError] = useState<string | null>(null);
  const [settings, setSettings] = useState(false);
  const stopping = useRef(false);
  const { colors } = useTheme();
  const secs = Math.floor((state.durationMillis ?? 0) / 1000);

  const stop = async (limit = false) => {
    if (stopping.current) return;
    stopping.current = true;
    try {
      const duration = (state.durationMillis ?? 0) / 1000;
      await recorder.stop();
      const uri = recorder.uri;
      if (limit) setError(VOICE_LIMIT);
      if (uri) {
        const web = Platform.OS === "web";
        onRecorded({ uri, name: `voice-note-${Date.now()}.${web ? "webm" : "m4a"}`, mimeType: web ? "audio/webm" : "audio/mp4", kind: "voice", duration_s: Math.min(600, Math.round(duration)) });
      }
    } catch {
      setError("Couldn't save the recording. Try again.");
    } finally {
      stopping.current = false;
    }
  };

  useEffect(() => {
    if (state.isRecording && (state.durationMillis ?? 0) >= 600000) stop(true);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [state.isRecording, state.durationMillis]);

  const start = async () => {
    setError(null);
    setSettings(false);
    try {
      let perm = await AudioModule.getRecordingPermissionsAsync();
      if (!perm.granted && perm.canAskAgain) perm = await AudioModule.requestRecordingPermissionsAsync();
      if (!perm.granted) {
        setError("Microphone access is off. Allow it to record voice notes.");
        setSettings(Platform.OS !== "web");
        return;
      }
      await setAudioModeAsync({ allowsRecording: true, playsInSilentMode: true });
      await recorder.prepareToRecordAsync();
      recorder.record();
    } catch {
      setError("Couldn't start recording on this device.");
    }
  };

  return (
    <View style={{ gap: space.sm }} testID={testID}>
      {error ? <Banner tone={error === VOICE_LIMIT ? "warning" : "error"} message={error} testID="voice-error-message" /> : null}
      {settings ? <Button label="Open Settings" variant="outline" icon="settings" onPress={() => Linking.openSettings()} testID="mic-open-settings-button" /> : null}
      {state.isRecording ? (
        <View style={{ flexDirection: "row", alignItems: "center", gap: space.md, padding: space.md, borderRadius: radius.md, backgroundColor: colors.errorSoft }}>
          <View style={{ width: 10, height: 10, borderRadius: 5, backgroundColor: colors.error }} />
          <T variant="bodyStrong" color="error" style={{ flex: 1 }} testID="voice-recording-timer">
            Recording {Math.floor(secs / 60)}:{String(secs % 60).padStart(2, "0")} / 10:00
          </T>
          <Button label="Stop" compact variant="danger" icon="square" onPress={() => stop()} testID="voice-stop-button" />
        </View>
      ) : (
        <Button label="Record voice note" variant="outline" icon="mic" onPress={start} testID="voice-record-button" />
      )}
    </View>
  );
}

export function VoicePlayer({ uri, label, testID }: { uri: string; label: string; testID?: string }) {
  const player = useAudioPlayer(uri);
  const st = useAudioPlayerStatus(player);
  const { colors } = useTheme();
  const toggle = () => {
    if (st.playing) player.pause();
    else {
      if (st.duration && st.currentTime >= st.duration - 0.2) player.seekTo(0);
      player.play();
    }
  };
  const fmt = (s: number) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
  return (
    <View style={{ flexDirection: "row", alignItems: "center", gap: space.md, padding: space.sm, borderRadius: radius.md, borderWidth: 1, borderColor: colors.border, backgroundColor: colors.surfaceSecondary }} testID={testID}>
      <Pressable onPress={toggle} testID={testID ? `${testID}-play` : undefined} style={{ width: 40, height: 40, borderRadius: 20, backgroundColor: colors.brandPrimary, alignItems: "center", justifyContent: "center" }}>
        <Icon name={st.playing ? "pause" : "play"} size={18} color="onBrandPrimary" />
      </Pressable>
      <View style={{ flex: 1, minWidth: 0 }}>
        <T variant="bodyStrong" numberOfLines={1}>
          {label}
        </T>
        <T variant="caption" color="muted">
          {fmt(st.currentTime || 0)} / {fmt(st.duration || 0)}
        </T>
      </View>
    </View>
  );
}

// ---------------- Display ----------------
function Thumb({ uri, onPress, testID, waiting }: { uri: string; onPress: () => void; testID?: string; waiting?: boolean }) {
  const { colors } = useTheme();
  return (
    <Pressable onPress={onPress} testID={testID} style={{ width: 96, height: 96, borderRadius: radius.md, overflow: "hidden", backgroundColor: colors.surfaceTertiary }}>
      <Image source={{ uri }} style={{ width: "100%", height: "100%" }} contentFit="cover" transition={150} />
      {waiting ? (
        <View style={{ position: "absolute", left: 4, bottom: 4, paddingHorizontal: 6, borderRadius: radius.pill, backgroundColor: colors.warningSoft }}>
          <T variant="label" color="warning">Waiting</T>
        </View>
      ) : null}
    </Pressable>
  );
}

export function PhotoPreview({ uri, onClose }: { uri: string | null; onClose: () => void }) {
  const insets = useSafeAreaInsets();
  return (
    <Modal visible={!!uri} transparent animationType="fade" onRequestClose={onClose}>
      {/* the photo viewer is always dark so images read the same in both themes */}
      <View style={{ flex: 1, backgroundColor: "#000000", paddingTop: insets.top, paddingBottom: insets.bottom }} testID="photo-preview">
        <Pressable onPress={onClose} testID="photo-preview-close" style={{ alignSelf: "flex-end", padding: space.lg }}>
          <Feather name="x" size={26} color="#FFFFFF" />
        </Pressable>
        {uri ? <Image source={{ uri }} style={{ flex: 1 }} contentFit="contain" /> : null}
      </View>
    </Modal>
  );
}

/** Server files + files still waiting in the offline queue for this owner. */
export function Attachments({ files, ownerId, testID = "attachments" }: { files: FileItem[]; ownerId: string; testID?: string }) {
  const { items } = useVisitQueue();
  const [preview, setPreview] = useState<string | null>(null);
  const queued = items.filter((q) => q.kind === "file" && q.file?.ownerId === ownerId).map((q) => q.file!);
  const photos = [...files.filter((f) => f.kind === "photo").map((f) => ({ key: f.id, uri: absUrl(f.url), waiting: false })), ...queued.filter((f) => f.kind === "photo").map((f, i) => ({ key: `q${i}`, uri: f.uri, waiting: true }))];
  const docs = files.filter((f) => f.kind === "document");
  const voices = files.filter((f) => f.kind === "voice");
  const qOther = queued.filter((f) => f.kind !== "photo");
  if (!photos.length && !docs.length && !voices.length && !qOther.length) return null;
  return (
    <View style={{ gap: space.md }} testID={testID}>
      {photos.length ? (
        <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: space.sm }}>
          {photos.map((p, i) => (
            <Thumb key={p.key} uri={p.uri} waiting={p.waiting} onPress={() => setPreview(p.uri)} testID={`attachment-photo-${i}`} />
          ))}
        </ScrollView>
      ) : null}
      {docs.map((d) => (
        <FileRow key={d.id} f={d} />
      ))}
      {voices.map((v, i) => (
        <VoicePlayer key={v.id} uri={absUrl(v.url)} label={`Voice note${v.duration_s ? ` · ${Math.round(v.duration_s)} s` : ""}${v.synced_later ? " · Synced later" : ""}`} testID={`attachment-voice-${i}`} />
      ))}
      {qOther.map((f, i) => (
        <View key={`qo${i}`} style={{ flexDirection: "row", gap: space.sm, alignItems: "center" }}>
          <Icon name={f.kind === "voice" ? "mic" : "file"} size={16} color="warning" />
          <T color="warning" style={{ flex: 1 }} numberOfLines={1}>
            {f.name} · waiting to sync
          </T>
        </View>
      ))}
      <PhotoPreview uri={preview} onClose={() => setPreview(null)} />
    </View>
  );
}

export function FileRow({ f }: { f: FileItem }) {
  const { colors } = useTheme();
  return (
    <Pressable onPress={() => openFile(f)} testID={`file-row-${f.id}`} style={({ pressed }) => ({ flexDirection: "row", alignItems: "center", gap: space.md, padding: space.md, borderRadius: radius.md, borderWidth: 1, borderColor: colors.border, backgroundColor: colors.surfaceSecondary, opacity: pressed ? 0.7 : 1 })}>
      <View style={{ width: 36, height: 36, borderRadius: radius.sm + 2, backgroundColor: colors.brandTertiary, alignItems: "center", justifyContent: "center" }}>
        <Icon name="file-text" size={18} color="onBrandTertiary" />
      </View>
      <View style={{ flex: 1, minWidth: 0 }}>
        <T variant="bodyStrong" numberOfLines={1} testID={`file-name-${f.id}`}>
          {f.name}
        </T>
        <T variant="caption" color="muted" numberOfLines={1} testID={`file-meta-${f.id}`}>
          {f.size_label} · {f.uploader.name} · {f.date}
          {f.synced_later ? " · Synced later" : ""}
        </T>
      </View>
      <Icon name="external-link" size={16} color="muted" />
    </Pressable>
  );
}
