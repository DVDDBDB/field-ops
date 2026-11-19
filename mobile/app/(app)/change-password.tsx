import { useRouter } from "expo-router";
import { useState } from "react";
import { View } from "react-native";
import { KeyboardAwareScrollView } from "react-native-keyboard-controller";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { useAuth } from "@/src/auth";
import { useTheme } from "@/src/theme";
import { useToast } from "@/src/toast";
import { Banner, Button, Input, ScreenHeader, space } from "@/src/ui";

export default function ChangePassword() {
  const { changePassword } = useAuth();
  const router = useRouter();
  const toast = useToast();
  const insets = useSafeAreaInsets();
  const { colors } = useTheme();
  const [current, setCurrent] = useState("");
  const [pw, setPw] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async () => {
    setError(null);
    if (pw.length < 8) return setError("Password must be at least 8 characters");
    if (pw !== confirm) return setError("Passwords don't match");
    setBusy(true);
    try {
      await changePassword(pw, current);
      toast("Password changed. Other sessions were signed out.");
      router.back();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  };

  return (
    <View style={{ flex: 1, backgroundColor: colors.surface }} testID="change-password-screen">
      <ScreenHeader title="Change password" back />
      <KeyboardAwareScrollView bottomOffset={24} keyboardShouldPersistTaps="handled" contentContainerStyle={{ padding: space.lg, gap: space.lg, paddingBottom: insets.bottom + space.xl }}>
        {error ? <Banner message={error} testID="change-password-error" /> : null}
        <Input label="Current password" testID="change-password-current-input" value={current} onChangeText={setCurrent} secure />
        <Input label="New password" testID="change-password-new-input" value={pw} onChangeText={setPw} placeholder="At least 8 characters" secure />
        <Input label="Confirm new password" testID="change-password-confirm-input" value={confirm} onChangeText={setConfirm} secure />
        <Button label="Update password" testID="change-password-submit-button" loading={busy} onPress={submit} />
      </KeyboardAwareScrollView>
    </View>
  );
}
