import { useQuery } from "@tanstack/react-query";
import { usePathname, useRouter } from "expo-router";
import { Pressable, StyleSheet } from "react-native";
import Animated, { FadeIn } from "react-native-reanimated";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { api } from "@/src/api";
import { useTheme } from "@/src/theme";
import { Icon, T, space } from "@/src/ui";

const TAB_ROUTES = ["/home", "/visits", "/customers", "/live", "/people", "/org", "/profile"];
const HIDDEN = ["/ask-ai", "/report", "/meeting-form", "/customer-form", "/person-form", "/site-form", "/follow-up-form", "/change-password", "/consent"];

/** REQ-328: floating "Ask AI" on every signed-in screen; hidden when Ask AI is off (REQ-341). */
export function AskAIButton() {
  const router = useRouter();
  const path = usePathname();
  const insets = useSafeAreaInsets();
  const { colors } = useTheme();
  const q = useQuery({ queryKey: ["ask-ai-status"], queryFn: () => api<{ enabled: boolean }>("/ask-ai/status"), staleTime: 60_000 });
  if (!q.data?.enabled || HIDDEN.some((h) => path.startsWith(h))) return null;
  const onTab = TAB_ROUTES.includes(path) || path === "/";
  // tab bar is 49pt + bottom inset; keep a 16pt gap above it
  const bottom = (onTab ? 49 + insets.bottom : insets.bottom) + space.lg;
  return (
    <Animated.View entering={FadeIn.duration(250)} style={[styles.wrap, { bottom }]} pointerEvents="box-none">
      <Pressable
        testID="ask-ai-fab"
        accessibilityRole="button"
        accessibilityLabel="Ask AI"
        onPress={() => router.push("/ask-ai")}
        style={({ pressed }) => [styles.fab, { backgroundColor: colors.brandPrimary, shadowColor: colors.shadow, transform: [{ scale: pressed ? 0.95 : 1 }] }]}
      >
        <Icon name="message-circle" size={18} color="onBrandPrimary" />
        <T variant="bodyStrong" color="onBrandPrimary">Ask AI</T>
      </Pressable>
    </Animated.View>
  );
}

const styles = StyleSheet.create({
  wrap: { position: "absolute", right: space.lg },
  fab: {
    height: 48,
    paddingHorizontal: space.lg,
    borderRadius: 24,
    flexDirection: "row",
    alignItems: "center",
    gap: space.sm,
    shadowOpacity: 0.2,
    shadowRadius: 10,
    shadowOffset: { width: 0, height: 4 },
    elevation: 6,
  },
});
