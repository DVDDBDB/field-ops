import { createContext, ReactNode, useCallback, useContext, useRef, useState } from "react";
import { View } from "react-native";
import Animated, { FadeInUp, FadeOutUp } from "react-native-reanimated";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { useTheme } from "@/src/theme";
import { Icon, radius, space, T } from "@/src/ui";

type Tone = "success" | "error" | "info";
type ToastState = { id: number; message: string; tone: Tone } | null;

const ToastContext = createContext<(message: string, tone?: Tone) => void>(() => {});

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toast, setToast] = useState<ToastState>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const insets = useSafeAreaInsets();
  const { colors } = useTheme();

  const show = useCallback((message: string, tone: Tone = "success") => {
    if (timer.current) clearTimeout(timer.current);
    setToast({ id: Date.now(), message, tone });
    timer.current = setTimeout(() => setToast(null), 3200);
  }, []);

  return (
    <ToastContext.Provider value={show}>
      {children}
      {toast ? (
        <View pointerEvents="none" style={{ position: "absolute", left: 0, right: 0, top: insets.top + space.sm, alignItems: "center", paddingHorizontal: space.lg }}>
          <Animated.View
            key={toast.id}
            entering={FadeInUp.duration(200)}
            exiting={FadeOutUp.duration(200)}
            testID="toast"
            style={{
              backgroundColor: colors.surfaceInverse,
              borderRadius: radius.md,
              paddingHorizontal: space.lg,
              paddingVertical: space.md,
              flexDirection: "row",
              alignItems: "center",
              gap: space.sm,
              maxWidth: 520,
              width: "100%",
              shadowColor: colors.shadow,
              shadowOpacity: 0.2,
              shadowRadius: 12,
              shadowOffset: { width: 0, height: 4 },
              elevation: 6,
            }}
          >
            <Icon
              name={toast.tone === "error" ? "alert-circle" : toast.tone === "info" ? "info" : "check-circle"}
              color={toast.tone === "error" ? "error" : "onSurfaceInverse"}
            />
            <T variant="bodyStrong" color="onSurfaceInverse" style={{ flex: 1 }} testID="toast-message">
              {toast.message}
            </T>
          </Animated.View>
        </View>
      ) : null}
    </ToastContext.Provider>
  );
}

export function useToast() {
  return useContext(ToastContext);
}
