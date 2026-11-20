import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "expo-router";
import { useEffect, useRef, useState } from "react";
import { ActivityIndicator, FlatList, Pressable, TextInput, View } from "react-native";
import { KeyboardStickyView } from "react-native-keyboard-controller";
import Animated, { FadeInUp } from "react-native-reanimated";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { api } from "@/src/api";
import { useTheme } from "@/src/theme";
import { Badge, Button, Icon, IconButton, radius, ScreenHeader, Sheet, space, T, fonts } from "@/src/ui";

type Link = { type: string; id: string } | null | undefined;
type Card =
  | { type: "employee"; title: string; subtitle?: string; status: string; link?: Link }
  | { type: "list"; title: string; items: { title: string; subtitle?: string; link?: Link }[]; link?: Link }
  | { type: "table"; title: string; columns: string[]; rows: (string | number)[][]; link?: Link };
type Action = { id: string; type: string; text: string; status: string; result?: string | null };
type Msg = { id: string; role: "user" | "assistant"; text: string; cards: Card[]; actions: Action[]; time: string };
type Reply = { conversation_id: string; question: Msg; answer: Msg; rate_limited?: boolean; unavailable?: boolean; message?: string };

const SUGGESTIONS = ["Where is Amit right now?", "Aaj kitni visits complete hui?", "Pending approvals?", "Who is nearest to Nehru Place IT Distributors?"];

function useOpenLink() {
  const router = useRouter();
  return (l: Link) => {
    if (!l) return;
    const map: Record<string, string> = {
      employee: `/person/${l.id}`,
      meeting: `/meeting/${l.id}`,
      customer: `/customer/${l.id}`,
      follow_up: "/follow-ups",
      visits: "/visits",
      leave: "/leave",
      expense: "/expenses",
      plan: "/plans-approval",
    };
    if (map[l.type]) router.push(map[l.type] as never);
  };
}

function DataCard({ c, i, mid }: { c: Card; i: number; mid: string }) {
  const { colors } = useTheme();
  const open = useOpenLink();
  const box = { borderRadius: radius.md, borderWidth: 1, borderColor: colors.border, backgroundColor: colors.surfaceSecondary, padding: space.md, gap: space.sm };
  if (c.type === "employee")
    return (
      <Pressable onPress={() => open(c.link)} style={box} testID={`ask-ai-card-${mid}-${i}`}>
        <View style={{ flexDirection: "row", alignItems: "center", gap: space.sm }}>
          <Icon name="user" size={16} color="brandPrimary" />
          <T variant="bodyStrong" style={{ flex: 1 }}>{c.title}</T>
          <Badge label={c.status} tone={c.status === "Checked in" ? "success" : "neutral"} />
        </View>
        {c.subtitle ? <T color="onSurfaceSecondary">{c.subtitle}</T> : null}
      </Pressable>
    );
  if (c.type === "table")
    return (
      <Pressable onPress={() => open(c.link)} style={box} testID={`ask-ai-card-${mid}-${i}`}>
        <T variant="label" color="muted">{c.title.toUpperCase()}</T>
        <View style={{ flexDirection: "row" }}>
          {c.columns.map((h) => (
            <T key={h} variant="caption" color="muted" style={{ flex: 1 }}>{h}</T>
          ))}
        </View>
        {c.rows.map((r, j) => (
          <View key={j} style={{ flexDirection: "row", borderTopWidth: 1, borderTopColor: colors.divider, paddingTop: space.xs }}>
            {r.map((v, k) => (
              <T key={k} variant={k === 0 ? "bodyStrong" : "body"} style={{ flex: 1 }} numberOfLines={1}>{String(v)}</T>
            ))}
          </View>
        ))}
        {!c.rows.length ? <T color="muted">No rows</T> : null}
      </Pressable>
    );
  return (
    <View style={box} testID={`ask-ai-card-${mid}-${i}`}>
      <T variant="label" color="muted">{c.title.toUpperCase()}</T>
      {c.items.length === 0 ? <T color="muted">Nothing here</T> : null}
      {c.items.slice(0, 8).map((it, j) => (
        <Pressable key={j} onPress={() => open(it.link ?? c.link)} style={({ pressed }) => ({ opacity: pressed ? 0.6 : 1, flexDirection: "row", alignItems: "center", gap: space.sm })}>
          <View style={{ flex: 1 }}>
            <T variant="bodyStrong" numberOfLines={1}>{it.title}</T>
            {it.subtitle ? <T variant="caption" color="muted" numberOfLines={1}>{it.subtitle}</T> : null}
          </View>
          {it.link || c.link ? <Icon name="chevron-right" size={16} color="muted" /> : null}
        </Pressable>
      ))}
    </View>
  );
}

function ActionCard({ a, onChange }: { a: Action; onChange: (a: Action) => void }) {
  const { colors } = useTheme();
  const [busy, setBusy] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const run = async (kind: "confirm" | "cancel") => {
    setBusy(kind);
    setErr(null);
    try {
      onChange(await api<Action>(`/ask-ai/actions/${a.id}/${kind}`, { method: "POST" }).then((r) => ({ ...a, ...r })));
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Could not apply");
    } finally {
      setBusy(null);
    }
  };
  return (
    <View style={{ borderRadius: radius.md, borderWidth: 1.5, borderColor: colors.brandPrimary, backgroundColor: colors.brandTertiary, padding: space.md, gap: space.sm }} testID={`ask-ai-action-${a.id}`}>
      <View style={{ flexDirection: "row", gap: space.sm, alignItems: "center" }}>
        <Icon name="zap" size={16} color="onBrandTertiary" />
        <T variant="label" color="onBrandTertiary">PROPOSED CHANGE</T>
      </View>
      <T variant="bodyStrong" testID={`ask-ai-action-text-${a.id}`}>{a.text}</T>
      {err ? <T color="error" testID={`ask-ai-action-error-${a.id}`}>{err}</T> : null}
      {a.status === "pending" ? (
        <View style={{ flexDirection: "row", gap: space.sm }}>
          <Button label="Confirm" icon="check" compact loading={busy === "confirm"} onPress={() => run("confirm")} style={{ flex: 1 }} testID={`ask-ai-action-confirm-${a.id}`} />
          <Button label="Cancel" variant="outline" compact loading={busy === "cancel"} onPress={() => run("cancel")} style={{ flex: 1 }} testID={`ask-ai-action-cancel-${a.id}`} />
        </View>
      ) : (
        <Badge label={a.status === "done" ? a.result || "Done" : a.status === "cancelled" ? "Cancelled" : a.result || a.status} tone={a.status === "done" ? "success" : a.status === "failed" ? "error" : "neutral"} testID={`ask-ai-action-status-${a.id}`} />
      )}
    </View>
  );
}

export default function AskAI() {
  const { colors } = useTheme();
  const insets = useSafeAreaInsets();
  const qc = useQueryClient();
  const [cid, setCid] = useState<string | null>(null);
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [text, setText] = useState("");
  const [notice, setNotice] = useState<string | null>(null);
  const [history, setHistory] = useState(false);
  const list = useRef<FlatList<Msg>>(null);
  const status = useQuery({ queryKey: ["ask-ai-status"], queryFn: () => api<{ enabled: boolean; message: string | null }>("/ask-ai/status") });
  const convs = useQuery({ queryKey: ["ask-ai-convs"], queryFn: () => api<{ items: { id: string; title: string; updated_at: string }[] }>("/ask-ai/conversations"), enabled: history });

  const send = useMutation({
    mutationFn: (q: string) => api<Reply>("/ask-ai/messages", { method: "POST", body: { text: q, conversation_id: cid } }),
    onMutate: (q) => {
      setNotice(null);
      setMsgs((m) => [...m, { id: `tmp-${Date.now()}`, role: "user", text: q, cards: [], actions: [], time: "" }]);
    },
    onSuccess: (r) => {
      if (r.rate_limited || r.unavailable) {
        setNotice(r.message ?? "AI assistant is unavailable right now");
        return;
      }
      setCid(r.conversation_id);
      setMsgs((m) => [...m.filter((x) => !x.id.startsWith("tmp-")), r.question, r.answer]);
      qc.invalidateQueries({ queryKey: ["ask-ai-convs"] });
    },
    onError: () => setNotice("AI assistant is unavailable right now"),
  });

  useEffect(() => {
    if (msgs.length) setTimeout(() => list.current?.scrollToEnd({ animated: true }), 80);
  }, [msgs.length, send.isPending]);

  const submit = (q?: string) => {
    const v = (q ?? text).trim();
    if (!v || send.isPending) return;
    setText("");
    send.mutate(v);
  };
  const openConv = async (id: string) => {
    setHistory(false);
    const r = await api<{ id: string; messages: Msg[] }>(`/ask-ai/conversations/${id}`);
    setCid(r.id);
    setMsgs(r.messages);
  };
  const setAction = (mid: string, a: Action) => setMsgs((m) => m.map((x) => (x.id === mid ? { ...x, actions: x.actions.map((y) => (y.id === a.id ? a : y)) } : x)));

  const disabled = status.data && !status.data.enabled;
  return (
    <View style={{ flex: 1, backgroundColor: colors.surface }} testID="ask-ai-screen">
      <ScreenHeader
        title="Ask AI"
        subtitle="Answers from your team's live data"
        back
        right={
          <View style={{ flexDirection: "row", gap: space.sm }}>
            <IconButton icon="clock" label="History" onPress={() => setHistory(true)} testID="ask-ai-history-button" />
            <IconButton icon="edit" label="New chat" onPress={() => { setCid(null); setMsgs([]); setNotice(null); }} testID="ask-ai-new-button" />
          </View>
        }
      />
      <FlatList
        ref={list}
        data={msgs}
        keyExtractor={(m) => m.id}
        contentContainerStyle={{ padding: space.lg, gap: space.md, flexGrow: 1 }}
        keyboardShouldPersistTaps="handled"
        ListEmptyComponent={
          <View style={{ flex: 1, justifyContent: "flex-end", gap: space.md }} testID="ask-ai-empty">
            <T variant="title">How can I help?</T>
            <T color="muted">Ask in English or Hinglish about locations, visits, follow-ups, leave or expenses. I only use data you're allowed to see.</T>
            <View style={{ gap: space.sm }}>
              {SUGGESTIONS.map((s, i) => (
                <Pressable key={s} onPress={() => submit(s)} testID={`ask-ai-suggestion-${i}`} style={({ pressed }) => ({ padding: space.md, borderRadius: radius.md, borderWidth: 1, borderColor: colors.border, backgroundColor: colors.surfaceSecondary, opacity: pressed ? 0.7 : 1 })}>
                  <T>{s}</T>
                </Pressable>
              ))}
            </View>
          </View>
        }
        renderItem={({ item }) => (
          <Animated.View entering={FadeInUp.duration(220)} style={{ alignItems: item.role === "user" ? "flex-end" : "flex-start", gap: space.sm }}>
            <View
              testID={`ask-ai-msg-${item.role}`}
              style={{
                maxWidth: "88%",
                padding: space.md,
                borderRadius: radius.lg,
                backgroundColor: item.role === "user" ? colors.brandPrimary : colors.surfaceSecondary,
                borderWidth: item.role === "user" ? 0 : 1,
                borderColor: colors.border,
              }}
            >
              <T color={item.role === "user" ? "onBrandPrimary" : "onSurface"}>{item.text}</T>
            </View>
            {item.cards.map((c, i) => (
              <View key={i} style={{ alignSelf: "stretch" }}>
                <DataCard c={c} i={i} mid={item.id} />
              </View>
            ))}
            {item.actions.map((a) => (
              <View key={a.id} style={{ alignSelf: "stretch" }}>
                <ActionCard a={a} onChange={(x) => setAction(item.id, x)} />
              </View>
            ))}
          </Animated.View>
        )}
        ListFooterComponent={
          send.isPending ? (
            <View style={{ flexDirection: "row", gap: space.sm, alignItems: "center", marginTop: space.md }} testID="ask-ai-thinking">
              <ActivityIndicator color={colors.brandPrimary} />
              <T color="muted">Checking your data…</T>
            </View>
          ) : undefined
        }
      />
      {notice || disabled ? (
        <View style={{ paddingHorizontal: space.lg, paddingBottom: space.sm }}>
          <T color="warning" variant="bodyStrong" testID="ask-ai-notice">{notice ?? status.data?.message}</T>
        </View>
      ) : null}
      <KeyboardStickyView offset={{ closed: 0, opened: insets.bottom }}>
        <View style={{ flexDirection: "row", gap: space.sm, alignItems: "flex-end", paddingHorizontal: space.lg, paddingTop: space.sm, paddingBottom: insets.bottom + space.sm, borderTopWidth: 1, borderTopColor: colors.divider, backgroundColor: colors.surface }}>
          <TextInput
            value={text}
            onChangeText={setText}
            placeholder="Ask about your team…"
            placeholderTextColor={colors.muted}
            multiline
            editable={!disabled}
            onSubmitEditing={() => submit()}
            testID="ask-ai-input"
            style={{ flex: 1, minHeight: 44, maxHeight: 120, borderRadius: radius.md, borderWidth: 1, borderColor: colors.border, backgroundColor: colors.surfaceSecondary, paddingHorizontal: space.md, paddingTop: 12, paddingBottom: 12, fontFamily: fonts.medium, fontSize: 15, color: colors.onSurface }}
          />
          <Pressable
            onPress={() => submit()}
            disabled={!text.trim() || send.isPending || !!disabled}
            testID="ask-ai-send-button"
            style={({ pressed }) => ({ width: 44, height: 44, borderRadius: 22, alignItems: "center", justifyContent: "center", backgroundColor: colors.brandPrimary, opacity: !text.trim() || send.isPending ? 0.5 : pressed ? 0.8 : 1 })}
          >
            <Icon name="send" size={18} color="onBrandPrimary" />
          </Pressable>
        </View>
      </KeyboardStickyView>
      <Sheet visible={history} onClose={() => setHistory(false)} title="Past conversations" testID="ask-ai-history-sheet">
        <View style={{ gap: space.sm }}>
          {convs.isLoading ? <ActivityIndicator color={colors.brandPrimary} /> : null}
          {(convs.data?.items ?? []).length === 0 && !convs.isLoading ? <T color="muted">No conversations yet</T> : null}
          {(convs.data?.items ?? []).slice(0, 12).map((c) => (
            <Pressable key={c.id} onPress={() => openConv(c.id)} testID={`ask-ai-conv-${c.id}`} style={({ pressed }) => ({ paddingVertical: space.md, borderBottomWidth: 1, borderBottomColor: colors.divider, opacity: pressed ? 0.6 : 1 })}>
              <T variant="bodyStrong" numberOfLines={1}>{c.title}</T>
              <T variant="caption" color="muted">{new Date(c.updated_at).toLocaleString("en-IN")}</T>
            </Pressable>
          ))}
        </View>
      </Sheet>
    </View>
  );
}
