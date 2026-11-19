import { Redirect, useRouter } from "expo-router";
import { useState } from "react";
import { Pressable, View } from "react-native";
import { KeyboardAwareScrollView } from "react-native-keyboard-controller";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { useAuth } from "@/src/auth";
import { useTheme } from "@/src/theme";
import { Banner, Button, Icon, Input, radius, space, T } from "@/src/ui";

const SHORT = "Password must be at least 8 characters";

/** Forced first-login password change. Nothing else is reachable until done. */
export default function SetPassword() {
  const { status, session, changePassword, logout } = useAuth();
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const { colors } = useTheme();
  const [pw, setPw] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  if (status !== "signedIn" || !session) return <Redirect href="/" />;
  if (!session.must_change_password) return <Redirect href="/home" />;

  const submit = async () => {
    setError(null);
    if (pw.length < 8) {
      setError(SHORT);
      return;
    }
    if (pw !== confirm) {
      setError("Passwords don't match");
      return;
    }
    setBusy(true);
    try {
      await changePassword(pw);
      router.replace("/home");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  };

  return (
    <View style={{ flex: 1, backgroundColor: colors.surface }} testID="set-password-screen">
      <KeyboardAwareScrollView
        bottomOffset={24}
        keyboardShouldPersistTaps="handled"
        contentContainerStyle={{
          paddingTop: insets.top + space.xxl,
          paddingBottom: insets.bottom + space.xl,
          paddingHorizontal: space.lg + 4,
          gap: space.lg,
          maxWidth: 560,
          width: "100%",
          alignSelf: "center",
        }}
      >
        <View style={{ width: 52, height: 52, borderRadius: radius.md, backgroundColor: colors.brandTertiary, alignItems: "center", justifyContent: "center" }}>
          <Icon name="lock" size={24} color="onBrandTertiary" />
        </View>
        <T variant="display">Set a new password</T>
        <T color="muted">
          Hi {session.user.name.split(" ")[0]}, you signed in with a temporary password. Choose your own password to continue.
        </T>
        {error ? <Banner message={error} testID="set-password-error-message" /> : null}
        <Input label="New password" testID="set-password-new-input" value={pw} onChangeText={setPw} placeholder="At least 8 characters" secure />
        <Input label="Confirm new password" testID="set-password-confirm-input" value={confirm} onChangeText={setConfirm} placeholder="Repeat password" secure onSubmitEditing={submit} />
        <Button label="Save and continue" testID="set-password-submit-button" loading={busy} onPress={submit} />
        <Pressable
          testID="set-password-logout-button"
          onPress={async () => {
            await logout();
            router.replace("/login");
          }}
          style={{ alignSelf: "center", minHeight: 44, justifyContent: "center" }}
        >
          <T variant="bodyStrong" color="muted">
            Log out
          </T>
        </Pressable>
      </KeyboardAwareScrollView>
    </View>
  );
}
