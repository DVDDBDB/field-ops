import { useState } from "react";
import { View } from "react-native";
import { KeyboardAwareScrollView } from "react-native-keyboard-controller";

import { api } from "@/src/api";
import { Banner, Button, Input, Sheet, space, T } from "@/src/ui";
import { inr } from "@/src/phase8/files";

export type Target = { kind: "leave" | "expense"; id: string; title: string; amount?: number; decision: "approve" | "reject" } | null;

/** Approve / reject with comment; expenses can be approved for a reduced amount with a reason (REQ-358). */
export function DecideSheet({ target, onClose, onDone }: { target: Target; onClose: () => void; onDone: () => void }) {
  const [comment, setComment] = useState("");
  const [amount, setAmount] = useState("");
  const [reason, setReason] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const close = () => {
    setComment("");
    setAmount("");
    setReason("");
    setErr(null);
    onClose();
  };
  const go = async () => {
    if (!target) return;
    setBusy(true);
    setErr(null);
    try {
      const body: Record<string, unknown> = { decision: target.decision, comment };
      if (target.kind === "expense" && target.decision === "approve" && amount.trim()) {
        body.approved_amount = Number(amount);
        body.reduce_reason = reason;
      }
      await api(`/${target.kind === "leave" ? "leave" : "expenses"}/${target.id}/decide`, { method: "POST", body });
      onDone();
      close();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  };
  return (
    <Sheet visible={!!target} onClose={close} title={target ? `${target.decision === "approve" ? "Approve" : "Reject"} · ${target.title}` : ""} testID="decide-sheet">
      <KeyboardAwareScrollView bottomOffset={24} keyboardShouldPersistTaps="handled" contentContainerStyle={{ gap: space.md }}>
        {err ? <Banner message={err} testID="decide-error" /> : null}
        {target?.kind === "expense" && target.decision === "approve" ? (
          <View style={{ gap: space.md }}>
            <T color="muted">Claimed {inr(target.amount)}. Leave the amount empty to approve in full.</T>
            <Input label="Approved amount (optional)" value={amount} onChangeText={setAmount} keyboardType="decimal-pad" prefix="₹" testID="decide-amount-input" />
            {amount.trim() ? <Input label="Reason for reduced amount" value={reason} onChangeText={setReason} testID="decide-reason-input" /> : null}
          </View>
        ) : null}
        <Input
          label={target?.decision === "reject" ? "Comment for the employee (required)" : "Comment (optional)"}
          value={comment}
          onChangeText={setComment}
          multiline
          testID="decide-comment-input"
        />
        <Button label={target?.decision === "reject" ? "Reject" : "Approve"} variant={target?.decision === "reject" ? "danger" : "primary"} loading={busy} onPress={go} testID="decide-submit-button" />
      </KeyboardAwareScrollView>
    </Sheet>
  );
}
