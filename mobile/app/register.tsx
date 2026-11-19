import { useRouter } from "expo-router";
import { useState } from "react";
import { View } from "react-native";
import { KeyboardAwareScrollView } from "react-native-keyboard-controller";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { useAuth } from "@/src/auth";
import { useTheme } from "@/src/theme";
import { Banner, Button, Input, ScreenHeader, space, T } from "@/src/ui";

export default function Register() {
  const { register } = useAuth();
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const { colors } = useTheme();
  const [form, setForm] = useState({ company_name: "", name: "", email: "", password: "" });
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof form) => (v: string) => setForm((f) => ({ ...f, [k]: v }));

  const submit = async () => {
    setError(null);
    if (!form.company_name.trim() || !form.name.trim() || !form.email.trim()) {
      setError("Fill in all fields");
      return;
    }
    if (form.password.length < 8) {
      setError("Password must be at least 8 characters");
      return;
    }
    setBusy(true);
    try {
      await register({ ...form, email: form.email.trim() });
      router.replace("/");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  };

  return (
    <View style={{ flex: 1, backgroundColor: colors.surface }}>
      <ScreenHeader title="Register your company" subtitle="You'll be the Super Admin" back />
      <KeyboardAwareScrollView
        bottomOffset={24}
        keyboardShouldPersistTaps="handled"
        contentContainerStyle={{ padding: space.lg, gap: space.lg, paddingBottom: insets.bottom + space.xl, maxWidth: 560, width: "100%", alignSelf: "center" }}
      >
        <T color="muted">Create a private workspace for your field team. Data stays isolated to your company. Defaults: Asia/Kolkata, INR.</T>
        {error ? <Banner message={error} testID="register-error-message" /> : null}
        <Input label="Company name" testID="register-company-input" value={form.company_name} onChangeText={set("company_name")} placeholder="e.g. Sharma Services Pvt Ltd" />
        <Input label="Your name" testID="register-name-input" value={form.name} onChangeText={set("name")} placeholder="Full name" autoComplete="name" />
        <Input
          label="Work email"
          testID="register-email-input"
          value={form.email}
          onChangeText={set("email")}
          placeholder="you@company.in"
          keyboardType="email-address"
          autoCapitalize="none"
          autoCorrect={false}
        />
        <Input label="Password" testID="register-password-input" value={form.password} onChangeText={set("password")} placeholder="At least 8 characters" secure />
        <Button label="Create company" testID="register-submit-button" loading={busy} onPress={submit} />
      </KeyboardAwareScrollView>
    </View>
  );
}
