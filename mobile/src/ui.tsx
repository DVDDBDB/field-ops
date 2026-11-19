import Feather from "@react-native-vector-icons/feather";
import { ComponentProps, ReactNode, useEffect, useState } from "react";
import {
  ActivityIndicator,
  Platform,
  Modal,
  Pressable,
  StyleProp,
  Text,
  TextInput,
  TextInputProps,
  TextProps,
  View,
  ViewStyle,
} from "react-native";
import Animated, { useAnimatedStyle, useSharedValue, withRepeat, withTiming } from "react-native-reanimated";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { useRouter } from "expo-router";

import { makeStyles, ThemeColors, useTheme } from "@/src/theme";

export const fonts = {
  regular: "PJS-400",
  medium: "PJS-500",
  semibold: "PJS-600",
  bold: "PJS-700",
  extrabold: "PJS-800",
};
export const space = { xs: 4, sm: 8, md: 12, lg: 16, xl: 24, xxl: 32, xxxl: 48 };
export const radius = { sm: 6, md: 12, lg: 20, pill: 999 };

export type IconName = ComponentProps<typeof Feather>["name"];
export type ColorKey = keyof ThemeColors;

const variants = {
  display: { fontSize: 28, lineHeight: 34, fontFamily: fonts.extrabold, letterSpacing: -0.6 },
  title: { fontSize: 22, lineHeight: 28, fontFamily: fonts.bold, letterSpacing: -0.3 },
  heading: { fontSize: 16, lineHeight: 22, fontFamily: fonts.bold },
  body: { fontSize: 14, lineHeight: 20, fontFamily: fonts.regular },
  bodyStrong: { fontSize: 14, lineHeight: 20, fontFamily: fonts.semibold },
  label: { fontSize: 12, lineHeight: 16, fontFamily: fonts.semibold, letterSpacing: 0.3 },
  caption: { fontSize: 12, lineHeight: 16, fontFamily: fonts.regular },
  metric: { fontSize: 26, lineHeight: 32, fontFamily: fonts.extrabold, letterSpacing: -0.5 },
} as const;

export function T({
  variant = "body",
  color = "onSurface",
  style,
  ...rest
}: TextProps & { variant?: keyof typeof variants; color?: ColorKey }) {
  const { colors } = useTheme();
  return <Text {...rest} style={[variants[variant], { color: colors[color] as string }, style]} />;
}

export function Icon({ name, size = 18, color = "onSurface" }: { name: IconName; size?: number; color?: ColorKey }) {
  const { colors } = useTheme();
  return <Feather name={name} size={size} color={colors[color] as string} />;
}

// ---------------- Button ----------------
type ButtonVariant = "primary" | "secondary" | "outline" | "ghost" | "danger";

export function Button({
  label,
  onPress,
  variant = "primary",
  icon,
  loading,
  disabled,
  testID,
  style,
  compact,
}: {
  label: string;
  onPress?: () => void;
  variant?: ButtonVariant;
  icon?: IconName;
  loading?: boolean;
  disabled?: boolean;
  testID?: string;
  style?: StyleProp<ViewStyle>;
  compact?: boolean;
}) {
  const s = useButtonStyles();
  const fg: Record<ButtonVariant, ColorKey> = {
    primary: "onBrandPrimary",
    secondary: "onBrandSecondary",
    outline: "onSurface",
    ghost: "brandPrimary",
    danger: "error",
  };
  const { colors } = useTheme();
  return (
    <Pressable
      testID={testID}
      accessibilityRole="button"
      onPress={onPress}
      disabled={disabled || loading}
      style={({ pressed }) => [
        s.base,
        compact && s.compact,
        s[variant],
        (disabled || loading) && s.disabled,
        pressed && s.pressed,
        style,
      ]}
    >
      {loading ? (
        <ActivityIndicator color={colors[fg[variant]] as string} />
      ) : (
        <>
          {icon ? <Icon name={icon} size={18} color={fg[variant]} /> : null}
          <T variant="bodyStrong" color={fg[variant]} numberOfLines={1}>
            {label}
          </T>
        </>
      )}
    </Pressable>
  );
}

const useButtonStyles = makeStyles((c) => ({
  base: {
    minHeight: 50,
    borderRadius: radius.md,
    paddingHorizontal: space.lg,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: space.sm,
  },
  compact: { minHeight: 40, paddingHorizontal: space.md },
  primary: { backgroundColor: c.brandPrimary },
  secondary: { backgroundColor: c.brandSecondary },
  outline: { backgroundColor: c.surfaceSecondary, borderWidth: 1, borderColor: c.borderStrong },
  ghost: { backgroundColor: "transparent" },
  danger: { backgroundColor: c.errorSoft },
  disabled: { opacity: 0.55 },
  pressed: { opacity: 0.85, transform: [{ scale: 0.98 }] },
}));

// ---------------- Input ----------------
export function Input({
  label,
  error,
  prefix,
  secure,
  testID,
  hint,
  style,
  ...rest
}: TextInputProps & { label: string; error?: string | null; prefix?: string; secure?: boolean; hint?: string }) {
  const s = useInputStyles();
  const { colors } = useTheme();
  const [hidden, setHidden] = useState(true);
  const [focused, setFocused] = useState(false);
  const [height, setHeight] = useState(96);
  return (
    <View style={s.wrap}>
      <T variant="label" color="onSurfaceTertiary">
        {label}
      </T>
      <View style={[s.box, focused && s.focused, !!error && s.errorBox]}>
        {prefix ? (
          <T variant="bodyStrong" color="onSurfaceTertiary" style={s.prefix}>
            {prefix}
          </T>
        ) : null}
        <TextInput
          testID={testID}
          placeholderTextColor={colors.muted}
          secureTextEntry={secure && hidden}
          autoCapitalize={secure ? "none" : rest.autoCapitalize}
          onFocus={(e) => {
            setFocused(true);
            rest.onFocus?.(e);
          }}
          onBlur={(e) => {
            setFocused(false);
            rest.onBlur?.(e);
          }}
          {...rest}
          onContentSizeChange={(e) => {
            // web reports scrollHeight (already includes padding); native reports text height only
            const h = Math.ceil(e.nativeEvent.contentSize.height) + (Platform.OS === "web" ? 0 : 24);
            if (rest.multiline) setHeight(Math.min(360, Math.max(96, h)));
            rest.onContentSizeChange?.(e);
          }}
          style={[s.input, rest.multiline ? { height, paddingTop: 12, textAlignVertical: "top" } : null, style]}
        />
        {secure ? (
          <Pressable
            testID={testID ? `${testID}-toggle-visibility` : undefined}
            onPress={() => setHidden((h) => !h)}
            hitSlop={10}
            style={s.eye}
          >
            <Icon name={hidden ? "eye" : "eye-off"} size={18} color="muted" />
          </Pressable>
        ) : null}
      </View>
      {error ? (
        <T variant="caption" color="error" testID={testID ? `${testID}-error` : undefined}>
          {error}
        </T>
      ) : hint ? (
        <T variant="caption" color="muted">
          {hint}
        </T>
      ) : null}
    </View>
  );
}

const useInputStyles = makeStyles((c) => ({
  wrap: { gap: space.xs + 2 },
  box: {
    minHeight: 50,
    borderRadius: radius.md,
    borderWidth: 1,
    borderColor: c.border,
    backgroundColor: c.surfaceSecondary,
    flexDirection: "row",
    alignItems: "center",
    paddingHorizontal: space.md,
  },
  focused: { borderColor: c.brandPrimary },
  errorBox: { borderColor: c.error },
  prefix: { marginRight: space.sm },
  input: { flex: 1, minHeight: 48, fontFamily: fonts.medium, fontSize: 15, color: c.onSurface, outlineWidth: 0 } as any,
  eye: { padding: space.xs },
}));

// ---------------- Card / Badge / Avatar / Chip ----------------
export function Card({ children, style, testID }: { children: ReactNode; style?: StyleProp<ViewStyle>; testID?: string }) {
  const s = useCardStyles();
  return (
    <View testID={testID} style={[s.card, style]}>
      {children}
    </View>
  );
}

const useCardStyles = makeStyles((c) => ({
  card: {
    backgroundColor: c.surfaceSecondary,
    borderRadius: radius.lg,
    borderWidth: 1,
    borderColor: c.border,
    padding: space.lg,
    shadowColor: c.shadow,
    shadowOpacity: 0.04,
    shadowRadius: 8,
    shadowOffset: { width: 0, height: 2 },
    elevation: 1,
  },
}));

type BadgeTone = "demo" | "neutral" | "brand" | "success" | "warning" | "error";

export function Badge({ label, tone = "neutral", testID }: { label: string; tone?: BadgeTone; testID?: string }) {
  const map: Record<BadgeTone, [ColorKey, ColorKey]> = {
    demo: ["warning", "onWarning"],
    neutral: ["surfaceTertiary", "onSurfaceTertiary"],
    brand: ["brandSecondary", "onBrandSecondary"],
    success: ["successSoft", "success"],
    warning: ["warningSoft", "warning"],
    error: ["errorSoft", "error"],
  };
  const { colors } = useTheme();
  const [bg, fg] = map[tone];
  return (
    <View
      testID={testID}
      style={{
        backgroundColor: colors[bg] as string,
        borderRadius: radius.pill,
        paddingHorizontal: space.sm,
        paddingVertical: 2,
        alignSelf: "flex-start",
        flexShrink: 0,
      }}
    >
      <T variant="label" color={fg} numberOfLines={1}>
        {label}
      </T>
    </View>
  );
}

export function Avatar({ name, size = 44 }: { name: string; size?: number }) {
  const { colors } = useTheme();
  const initials = name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((p) => p[0]?.toUpperCase())
    .join("");
  return (
    <View
      style={{
        width: size,
        height: size,
        borderRadius: size / 2,
        backgroundColor: colors.brandSecondary,
        alignItems: "center",
        justifyContent: "center",
        flexShrink: 0,
      }}
    >
      <Text style={{ fontFamily: fonts.bold, fontSize: size * 0.36, color: colors.onBrandSecondary }}>{initials}</Text>
    </View>
  );
}

export function Chip({
  label,
  selected,
  onPress,
  testID,
}: {
  label: string;
  selected?: boolean;
  onPress: () => void;
  testID?: string;
}) {
  const { colors } = useTheme();
  return (
    <Pressable
      testID={testID}
      onPress={onPress}
      style={{
        height: 36,
        flexShrink: 0,
        paddingHorizontal: space.md + 2,
        borderRadius: radius.pill,
        justifyContent: "center",
        borderWidth: 1,
        borderColor: selected ? colors.brandPrimary : colors.border,
        backgroundColor: selected ? colors.brandPrimary : colors.surfaceSecondary,
      }}
    >
      <T variant="bodyStrong" color={selected ? "onBrandPrimary" : "onSurfaceSecondary"} numberOfLines={1}>
        {label}
      </T>
    </Pressable>
  );
}

// ---------------- Layout helpers ----------------
export function ScreenHeader({
  title,
  subtitle,
  back,
  right,
  testID,
}: {
  title: string;
  subtitle?: string;
  back?: boolean;
  right?: ReactNode;
  testID?: string;
}) {
  const insets = useSafeAreaInsets();
  const router = useRouter();
  const s = useHeaderStyles();
  return (
    <View style={[s.wrap, { paddingTop: insets.top + space.sm }]} testID={testID}>
      <View style={s.row}>
        {back ? (
          <Pressable
            testID="header-back-button"
            onPress={() => (router.canGoBack() ? router.back() : router.replace("/home"))}
            style={({ pressed }) => [s.back, pressed && { opacity: 0.6 }]}
            hitSlop={8}
          >
            <Icon name="chevron-left" size={24} />
          </Pressable>
        ) : null}
        <View style={s.titles}>
          <T variant="title" numberOfLines={1}>
            {title}
          </T>
          {subtitle ? (
            <T variant="caption" color="muted" numberOfLines={1}>
              {subtitle}
            </T>
          ) : null}
        </View>
        {right}
      </View>
    </View>
  );
}

const useHeaderStyles = makeStyles((c) => ({
  wrap: {
    backgroundColor: c.surface,
    paddingHorizontal: space.lg,
    paddingBottom: space.md,
    borderBottomWidth: 1,
    borderBottomColor: c.divider,
  },
  row: { flexDirection: "row", alignItems: "center", gap: space.sm, minHeight: 44 },
  back: { width: 40, height: 44, alignItems: "flex-start", justifyContent: "center", marginLeft: -space.xs },
  titles: { flex: 1, minWidth: 0 },
}));

export function IconButton({
  icon,
  onPress,
  testID,
  label,
}: {
  icon: IconName;
  onPress: () => void;
  testID?: string;
  label?: string;
}) {
  const { colors } = useTheme();
  return (
    <Pressable
      testID={testID}
      accessibilityLabel={label}
      onPress={onPress}
      style={({ pressed }) => ({
        width: 44,
        height: 44,
        borderRadius: 22,
        alignItems: "center",
        justifyContent: "center",
        backgroundColor: colors.surfaceSecondary,
        borderWidth: 1,
        borderColor: colors.border,
        opacity: pressed ? 0.7 : 1,
      })}
    >
      <Icon name={icon} size={20} />
    </Pressable>
  );
}

export function SectionTitle({ children, right }: { children: string; right?: ReactNode }) {
  return (
    <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between", marginBottom: space.sm }}>
      <T variant="label" color="muted" style={{ textTransform: "uppercase", letterSpacing: 0.8 }}>
        {children}
      </T>
      {right}
    </View>
  );
}

export function ListRow({
  icon,
  label,
  value,
  onPress,
  testID,
  danger,
  last,
}: {
  icon?: IconName;
  label: string;
  value?: string | null;
  onPress?: () => void;
  testID?: string;
  danger?: boolean;
  last?: boolean;
}) {
  const { colors } = useTheme();
  const content = (
    <View
      style={{
        flexDirection: "row",
        alignItems: "center",
        gap: space.md,
        minHeight: 52,
        paddingVertical: space.sm,
        borderBottomWidth: last ? 0 : 1,
        borderBottomColor: colors.divider,
      }}
    >
      {icon ? (
        <View
          style={{
            width: 34,
            height: 34,
            borderRadius: radius.sm + 4,
            backgroundColor: danger ? colors.errorSoft : colors.brandTertiary,
            alignItems: "center",
            justifyContent: "center",
          }}
        >
          <Icon name={icon} size={17} color={danger ? "error" : "onBrandTertiary"} />
        </View>
      ) : null}
      <View style={{ flex: 1, minWidth: 0 }}>
        <T variant={value !== undefined ? "caption" : "bodyStrong"} color={danger ? "error" : value !== undefined ? "muted" : "onSurface"}>
          {label}
        </T>
        {value !== undefined ? (
          <T variant="bodyStrong" numberOfLines={2}>
            {value || "—"}
          </T>
        ) : null}
      </View>
      {onPress ? <Icon name="chevron-right" size={18} color="muted" /> : null}
    </View>
  );
  if (!onPress) return <View testID={testID}>{content}</View>;
  return (
    <Pressable testID={testID} onPress={onPress} style={({ pressed }) => ({ opacity: pressed ? 0.6 : 1 })}>
      {content}
    </Pressable>
  );
}

export function EmptyState({
  icon,
  title,
  body,
  action,
  testID,
}: {
  icon: IconName;
  title: string;
  body?: string;
  action?: ReactNode;
  testID?: string;
}) {
  const { colors } = useTheme();
  return (
    <View testID={testID} style={{ alignItems: "center", paddingVertical: space.xxl, paddingHorizontal: space.xl, gap: space.sm }}>
      <View
        style={{
          width: 64,
          height: 64,
          borderRadius: 32,
          backgroundColor: colors.brandTertiary,
          alignItems: "center",
          justifyContent: "center",
          marginBottom: space.sm,
        }}
      >
        <Icon name={icon} size={26} color="onBrandTertiary" />
      </View>
      <T variant="heading" style={{ textAlign: "center" }}>
        {title}
      </T>
      {body ? (
        <T color="muted" style={{ textAlign: "center" }}>
          {body}
        </T>
      ) : null}
      {action ? <View style={{ marginTop: space.md, alignSelf: "stretch" }}>{action}</View> : null}
    </View>
  );
}

export function NoAccess({ title }: { title: string }) {
  const router = useRouter();
  const { colors } = useTheme();
  return (
    <View style={{ flex: 1, backgroundColor: colors.surface }} testID="no-access-screen">
      <ScreenHeader title={title} back />
      <EmptyState
        icon="lock"
        title="You don't have access"
        body="Your role can't open this screen. Ask your Super Admin if you need it."
        testID="no-access-state"
        action={<Button label="Go to Home" variant="outline" icon="home" onPress={() => router.replace("/home")} testID="no-access-home-button" />}
      />
    </View>
  );
}

export function ErrorState({ message, onRetry }: { message: string; onRetry: () => void }) {
  return (
    <EmptyState
      icon="alert-circle"
      title="Couldn't load this"
      body={message}
      testID="error-state"
      action={<Button label="Retry" variant="outline" icon="refresh-cw" onPress={onRetry} testID="error-retry-button" />}
    />
  );
}

export function Skeleton({ height = 64, style }: { height?: number; style?: StyleProp<ViewStyle> }) {
  const { colors } = useTheme();
  const o = useSharedValue(0.5);
  useEffect(() => {
    o.value = withRepeat(withTiming(1, { duration: 700 }), -1, true);
  }, [o]);
  const a = useAnimatedStyle(() => ({ opacity: o.value }));
  return <Animated.View style={[{ height, borderRadius: radius.md, backgroundColor: colors.surfaceTertiary }, a, style]} />;
}

export function Banner({ message, tone = "error", testID }: { message: string; tone?: "error" | "warning" | "success"; testID?: string }) {
  const { colors } = useTheme();
  const bg = tone === "error" ? colors.errorSoft : tone === "warning" ? colors.warningSoft : colors.successSoft;
  const fg: ColorKey = tone;
  return (
    <View testID={testID} style={{ backgroundColor: bg, borderRadius: radius.md, padding: space.md, flexDirection: "row", gap: space.sm, alignItems: "flex-start" }}>
      <Icon name={tone === "success" ? "check-circle" : "alert-circle"} size={18} color={fg} />
      <T variant="bodyStrong" color={fg} style={{ flex: 1 }}>
        {message}
      </T>
    </View>
  );
}

// ---------------- Bottom sheet (Modal) ----------------
export function Sheet({
  visible,
  onClose,
  title,
  children,
  testID,
}: {
  visible: boolean;
  onClose: () => void;
  title: string;
  children: ReactNode;
  testID?: string;
}) {
  const insets = useSafeAreaInsets();
  const s = useSheetStyles();
  return (
    <Modal visible={visible} transparent animationType="slide" onRequestClose={onClose} statusBarTranslucent>
      <View style={s.root}>
        <Pressable style={s.backdrop} onPress={onClose} testID={testID ? `${testID}-backdrop` : undefined} />
        <View style={[s.sheet, { paddingBottom: insets.bottom + space.lg }]} testID={testID}>
          <View style={s.handle} />
          <View style={s.head}>
            <T variant="heading" style={{ flex: 1 }} numberOfLines={2}>
              {title}
            </T>
            <Pressable onPress={onClose} hitSlop={10} testID={testID ? `${testID}-close` : undefined}>
              <Icon name="x" size={22} color="muted" />
            </Pressable>
          </View>
          {children}
        </View>
      </View>
    </Modal>
  );
}

const useSheetStyles = makeStyles((c) => ({
  root: { flex: 1, justifyContent: "flex-end" },
  backdrop: { ...({ position: "absolute", top: 0, left: 0, right: 0, bottom: 0 } as const), backgroundColor: c.backdrop },
  sheet: {
    backgroundColor: c.surfaceSecondary,
    borderTopLeftRadius: radius.lg,
    borderTopRightRadius: radius.lg,
    paddingHorizontal: space.lg,
    paddingTop: space.sm,
    maxHeight: "85%",
  },
  handle: { alignSelf: "center", width: 40, height: 4, borderRadius: 2, backgroundColor: c.borderStrong, marginBottom: space.md },
  head: { flexDirection: "row", alignItems: "center", marginBottom: space.lg, gap: space.md },
}));
