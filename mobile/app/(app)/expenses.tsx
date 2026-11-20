import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { RefreshControl, ScrollView, View } from "react-native";
import { KeyboardAwareScrollView } from "react-native-keyboard-controller";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { api } from "@/src/api";
import { useSession } from "@/src/auth";
import { DateField, useCompanyNow } from "@/src/pickers";
import { useTheme } from "@/src/theme";
import { useToast } from "@/src/toast";
import { Badge, Banner, Button, Card, Chip, EmptyState, Input, ScreenHeader, Sheet, Skeleton, space, T } from "@/src/ui";
import { PhotoPickerSheet } from "@/src/visits/attachments";
import { inr, uploadImage } from "@/src/phase8/files";

type Exp = {
  id: string; type: string; date: string; amount: number; approved_amount?: number | null; km?: number | null; rate?: number | null;
  status: string; over_limit: boolean; comment?: string | null; reduce_reason?: string | null; paid_ref?: string | null; paid_date?: string | null;
};
const day = (d: string) => new Date(`${d}T00:00:00`).toLocaleDateString("en-IN", { day: "2-digit", month: "short" });
const TYPES = ["Travel allowance", "Fuel", "Food", "Lodging", "Parking/Toll", "Other"];
const TONE: Record<string, "warning" | "success" | "error" | "brand"> = { submitted: "warning", approved: "success", rejected: "error", paid: "brand" };

function NewClaim({ visible, onClose, onDone }: { visible: boolean; onClose: () => void; onDone: () => void }) {
  const { user } = useSession();
  const now = useCompanyNow();
  const [type, setType] = useState("Travel allowance");
  const [date, setDate] = useState("");
  const [amount, setAmount] = useState("");
  const [notes, setNotes] = useState("");
  const [receipt, setReceipt] = useState<{ id: string; name: string } | null>(null);
  const [picker, setPicker] = useState(false);
  const [ta, setTa] = useState<{ available: boolean; km?: number; rate?: number; amount?: number; message?: string } | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (!date && now.today) setDate(now.today);
  }, [now.today, date]);
  useEffect(() => {
    if (type !== "Travel allowance" || !date) return;
    let live = true;
    api<typeof ta>(`/expenses/travel-allowance?date=${date}`).then((r) => live && setTa(r)).catch(() => live && setTa(null));
    return () => {
      live = false;
    };
  }, [type, date]);
  const go = async () => {
    setBusy(true);
    setErr(null);
    try {
      await api("/expenses", { method: "POST", body: { type, date, amount: type === "Travel allowance" ? null : Number(amount), receipt_file_id: receipt?.id ?? null, notes } });
      onDone();
      onClose();
      setAmount("");
      setNotes("");
      setReceipt(null);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  };
  return (
    <Sheet visible={visible} onClose={onClose} title="New expense" testID="expense-new-sheet">
      <KeyboardAwareScrollView bottomOffset={24} keyboardShouldPersistTaps="handled" contentContainerStyle={{ gap: space.md }}>
        {err ? <Banner message={err} testID="expense-error" /> : null}
        <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: space.sm }}>
          {TYPES.map((t) => (
            <Chip key={t} label={t} selected={type === t} onPress={() => setType(t)} testID={`expense-type-${t.replace(/\W+/g, "-").toLowerCase()}`} />
          ))}
        </ScrollView>
        <DateField label="Date" value={date} onChange={setDate} testID="expense-date-input" />
        {type === "Travel allowance" ? (
          <Card style={{ gap: space.xs }} testID="expense-ta-preview">
            {ta?.available ? (
              <>
                <T variant="caption" color="muted">From your tracked route (read-only)</T>
                <T variant="heading">{ta.km} km × {inr(ta.rate)}/km = {inr(ta.amount)}</T>
              </>
            ) : (
              <T color="muted">{ta?.message ?? "Checking tracked distance…"}</T>
            )}
          </Card>
        ) : (
          <>
            <Input label="Amount" value={amount} onChangeText={setAmount} keyboardType="decimal-pad" prefix="₹" testID="expense-amount-input" />
            <Button label={receipt ? `Receipt: ${receipt.name}` : "Attach receipt photo"} variant="outline" icon={receipt ? "check" : "camera"} onPress={() => setPicker(true)} testID="expense-receipt-button" />
          </>
        )}
        <Input label="Notes" value={notes} onChangeText={setNotes} testID="expense-notes-input" />
        <Button label="Submit claim" icon="send" loading={busy} onPress={go} disabled={type === "Travel allowance" && !ta?.available} testID="expense-submit-button" />
      </KeyboardAwareScrollView>
      <PhotoPickerSheet
        visible={picker}
        onClose={() => setPicker(false)}
        onPicked={async (f) => {
          try {
            const r = await uploadImage({ uri: f.uri, name: f.name, mimeType: f.mimeType, ownerType: "receipt", ownerId: user.id });
            setReceipt({ id: r.id, name: f.name });
          } catch (e) {
            setErr(e instanceof Error ? e.message : "Upload failed");
          }
        }}
      />
    </Sheet>
  );
}

export default function Expenses() {
  const { colors } = useTheme();
  const insets = useSafeAreaInsets();
  const toast = useToast();
  const [open, setOpen] = useState(false);
  const q = useQuery({ queryKey: ["expenses-mine"], queryFn: () => api<{ items: Exp[] }>("/expenses?mine=true") });
  const total = (q.data?.items ?? []).filter((e) => e.status === "submitted").reduce((s, e) => s + e.amount, 0);
  return (
    <View style={{ flex: 1, backgroundColor: colors.surface }} testID="expenses-screen">
      <ScreenHeader title="Expenses" subtitle={q.data ? `${inr(total)} awaiting approval` : undefined} back right={<Button label="New" icon="plus" compact onPress={() => setOpen(true)} testID="expense-new-button" />} />
      <ScrollView contentContainerStyle={{ padding: space.lg, gap: space.sm, paddingBottom: insets.bottom + space.xxxl * 2 }} refreshControl={<RefreshControl refreshing={q.isRefetching} onRefresh={() => { q.refetch(); }} tintColor={colors.brandPrimary} />}>
        {q.isLoading ? <Skeleton /> : null}
        {q.data?.items.length === 0 ? <EmptyState icon="credit-card" title="No expenses yet" body="Claim travel allowance from your tracked km, or add fuel, food and other receipts." testID="expenses-empty" /> : null}
        {(q.data?.items ?? []).map((e) => (
          <Card key={e.id} style={{ gap: space.xs }} testID={`expense-row-${e.id}`}>
            <View style={{ flexDirection: "row", alignItems: "center", gap: space.sm }}>
              <T variant="bodyStrong" style={{ flex: 1 }}>{e.type}</T>
              <Badge label={e.status[0].toUpperCase() + e.status.slice(1)} tone={TONE[e.status]} testID={`expense-status-${e.id}`} />
            </View>
            <T variant="heading">
              {inr(e.approved_amount != null && e.approved_amount !== e.amount ? e.approved_amount : e.amount)}
              {e.approved_amount != null && e.approved_amount !== e.amount ? <T color="muted"> of {inr(e.amount)}</T> : null}
            </T>
            <T variant="caption" color="muted">
              {day(e.date)}
              {e.km != null ? ` · ${e.km} km × ${inr(e.rate)}/km` : ""}
              {e.over_limit ? " · over policy limit" : ""}
            </T>
            {e.reduce_reason ? <T variant="caption">Reduced: {e.reduce_reason}</T> : null}
            {e.comment ? <T variant="caption">“{e.comment}”</T> : null}
            {e.paid_ref ? <T variant="caption" color="success">Paid {e.paid_date ? day(e.paid_date) : ""} · Ref {e.paid_ref}</T> : null}
          </Card>
        ))}
      </ScrollView>
      <NewClaim visible={open} onClose={() => setOpen(false)} onDone={() => { toast("Expense submitted"); q.refetch(); }} />
    </View>
  );
}
