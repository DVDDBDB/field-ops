import { Redirect, useRouter } from "expo-router";
import { useState } from "react";
import { Pressable, View } from "react-native";
import { KeyboardAwareScrollView } from "react-native-keyboard-controller";
import Animated, { FadeInDown } from "react-native-reanimated";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { Role } from "@/src/api";
import { useAuth } from "@/src/auth";
import { makeStyles, useTheme } from "@/src/theme";
import { Badge, Banner, Button, Icon, IconName, Input, radius, space, T } from "@/src/ui";

const DEMO_ROLES: { role: Role; label: string; icon: IconName }[] = [
  { role: "super_admin", label: "Super Admin", icon: "shield" },
  { role: "admin", label: "Admin", icon: "briefcase" },
  { role: "regional_manager", label: "Regional Manager", icon: "map" },
  { role: "supervisor", label: "Supervisor", icon: "users" },
  { role: "field_employee", label: "Field Employee", icon: "navigation" },
];

export default function Login() {
  const { status, session, login, demoLogin, googleLogin, authError, clearAuthError } = useAuth();
  const insets = useSafeAreaInsets();
  const router = useRouter();
  const s = useStyles();
  const { colors } = useTheme();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  if (status === "signedIn" && session) return <Redirect href="/" />;

  const run = async (key: string, fn: () => Promise<void>) => {
    setError(null);
    clearAuthError();
    setBusy(key);
    try {
      await fn();
      router.replace("/");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong");
    } finally {
      setBusy(null);
    }
  };

  const submit = () => {
    if (!email.trim() || !password) {
      setError("Enter your email and password");
      return;
    }
    run("password", () => login(email.trim(), password));
  };

  const shownError = error ?? authError;

  return (
    <View style={s.root}>
      <KeyboardAwareScrollView
        bottomOffset={24}
        keyboardShouldPersistTaps="handled"
        contentContainerStyle={[s.content, { paddingTop: insets.top + space.xl, paddingBottom: insets.bottom + space.xl }]}
      >
        <Animated.View entering={FadeInDown.duration(350)} style={s.brandRow}>
          <View style={s.logo}>
            <Icon name="navigation" size={22} color="onBrandPrimary" />
          </View>
          <View style={{ flex: 1 }}>
            <T variant="heading">FieldPilot AI</T>
            <T variant="caption" color="muted">
              Field workforce, organised
            </T>
          </View>
        </Animated.View>

        <Animated.View entering={FadeInDown.delay(60).duration(350)}>
          <T variant="display" style={{ marginTop: space.xl }}>
            Sign in
          </T>
          <T color="muted" style={{ marginTop: space.xs }}>
            Welcome back. Sign in to see your team and your day.
          </T>
        </Animated.View>

        <Animated.View entering={FadeInDown.delay(120).duration(350)} style={s.card}>
          {shownError ? <Banner message={shownError} testID="login-error-message" /> : null}
          <Input
            label="Work email"
            testID="login-email-input"
            value={email}
            onChangeText={setEmail}
            placeholder="you@company.in"
            keyboardType="email-address"
            autoCapitalize="none"
            autoCorrect={false}
            autoComplete="email"
            returnKeyType="next"
          />
          <Input
            label="Password"
            testID="login-password-input"
            value={password}
            onChangeText={setPassword}
            placeholder="Your password"
            secure
            returnKeyType="go"
            onSubmitEditing={submit}
          />
          <Button label="Sign in" testID="login-submit-button" loading={busy === "password"} disabled={!!busy && busy !== "password"} onPress={submit} />
          <View style={s.orRow}>
            <View style={s.line} />
            <T variant="caption" color="muted">
              or
            </T>
            <View style={s.line} />
          </View>
          <Button
            label="Continue with Google"
            variant="outline"
            icon="log-in"
            testID="login-google-button"
            loading={busy === "google"}
            onPress={() => run("google", googleLogin)}
          />
          <T variant="caption" color="muted" style={{ textAlign: "center" }}>
            Google sign-in works only for people already added by their company admin.
          </T>
        </Animated.View>

        <Animated.View entering={FadeInDown.delay(180).duration(350)} style={s.demo} testID="demo-roles-section">
          <View style={s.demoHead}>
            <T variant="heading" style={{ flexShrink: 1 }}>
              Try a demo role
            </T>
            <Badge label="Demo" tone="demo" testID="demo-roles-badge" />
          </View>
          <T variant="caption" color="muted">
            One tap into Acme Field Services Pvt Ltd (Demo). Sample data only.
          </T>
          <View style={s.grid}>
            {DEMO_ROLES.map((d) => (
              <Pressable
                key={d.role}
                testID={`demo-login-${d.role}-button`}
                disabled={!!busy}
                onPress={() => run(d.role, () => demoLogin(d.role))}
                style={({ pressed }) => [s.demoBtn, pressed && { opacity: 0.75, transform: [{ scale: 0.98 }] }]}
              >
                <View style={s.demoIcon}>
                  <Icon name={d.icon} size={16} color="onBrandTertiary" />
                </View>
                <T variant="bodyStrong" style={{ flex: 1 }} numberOfLines={2}>
                  {d.label}
                </T>
                {busy === d.role ? <Icon name="loader" size={16} color="muted" /> : <Icon name="arrow-right" size={16} color="muted" />}
              </Pressable>
            ))}
          </View>
        </Animated.View>

        <Pressable testID="register-company-link" onPress={() => router.push("/register")} style={s.registerRow}>
          <T color="muted">New to FieldPilot?</T>
          <T variant="bodyStrong" color="brandPrimary">
            Register your company
          </T>
        </Pressable>
        <View style={{ height: 1, backgroundColor: colors.surface }} />
      </KeyboardAwareScrollView>
    </View>
  );
}

const useStyles = makeStyles((c) => ({
  root: { flex: 1, backgroundColor: c.surface },
  content: { paddingHorizontal: space.lg + 4, maxWidth: 560, width: "100%", alignSelf: "center" },
  brandRow: { flexDirection: "row", alignItems: "center", gap: space.md },
  logo: { width: 44, height: 44, borderRadius: radius.md, backgroundColor: c.brandPrimary, alignItems: "center", justifyContent: "center" },
  card: {
    marginTop: space.xl,
    backgroundColor: c.surfaceSecondary,
    borderRadius: radius.lg,
    borderWidth: 1,
    borderColor: c.border,
    padding: space.lg,
    gap: space.lg,
  },
  orRow: { flexDirection: "row", alignItems: "center", gap: space.md },
  line: { flex: 1, height: 1, backgroundColor: c.divider },
  demo: { marginTop: space.xl, gap: space.sm },
  demoHead: { flexDirection: "row", alignItems: "center", gap: space.sm },
  grid: { flexDirection: "row", flexWrap: "wrap", gap: space.sm, marginTop: space.sm },
  demoBtn: {
    flexGrow: 1,
    flexBasis: "46%",
    minHeight: 56,
    flexDirection: "row",
    alignItems: "center",
    gap: space.sm,
    paddingHorizontal: space.md,
    paddingVertical: space.sm,
    borderRadius: radius.md,
    backgroundColor: c.surfaceSecondary,
    borderWidth: 1,
    borderColor: c.border,
    borderStyle: "dashed",
  },
  demoIcon: { width: 30, height: 30, borderRadius: 15, backgroundColor: c.brandTertiary, alignItems: "center", justifyContent: "center" },
  registerRow: { flexDirection: "row", flexWrap: "wrap", justifyContent: "center", gap: space.xs, marginTop: space.xl, minHeight: 44, alignItems: "center" },
}));
