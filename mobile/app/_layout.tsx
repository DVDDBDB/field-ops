import { QueryClientProvider } from "@tanstack/react-query";
import { useFonts } from "expo-font";
import { Stack } from "expo-router";
import { StatusBar } from "expo-status-bar";
import { useEffect, useState } from "react";
import { LogBox, StyleSheet } from "react-native";
import { GestureHandlerRootView } from "react-native-gesture-handler";
import { KeyboardProvider } from "react-native-keyboard-controller";
import { SafeAreaProvider } from "react-native-safe-area-context";

import { AuthProvider } from "@/src/auth";
import { ErrorBoundary } from "@/src/components/error-boundary";
import { queryClient } from "@/src/query-client";
import { loadThemePreference, useTheme } from "@/src/theme";
import { ToastProvider } from "@/src/toast";
// Background location task must be registered at startup (top-level defineTask).
import "@/src/tracking/task";

// Disable logbox errors etc so that users can see the app
// and agent works as expected.
LogBox.ignoreAllLogs(true);

function ThemedStack() {
  const { scheme, colors } = useTheme();
  return (
    <>
      <StatusBar style={scheme === "dark" ? "light" : "dark"} />
      <Stack screenOptions={{ headerShown: false, contentStyle: { backgroundColor: colors.surface } }} />
    </>
  );
}

export default function RootLayout() {
  // Fonts (incl. the Feather icon font, prewarmed so icons render in Expo Go Android).
  const [fontsLoaded, fontError] = useFonts({
    "PJS-400": require("../assets/fonts/PlusJakartaSans-400.ttf"),
    "PJS-500": require("../assets/fonts/PlusJakartaSans-500.ttf"),
    "PJS-600": require("../assets/fonts/PlusJakartaSans-600.ttf"),
    "PJS-700": require("../assets/fonts/PlusJakartaSans-700.ttf"),
    "PJS-800": require("../assets/fonts/PlusJakartaSans-800.ttf"),
    Feather: require("@react-native-vector-icons/feather/fonts/Feather.ttf"),
  });
  const [themeReady, setThemeReady] = useState(false);

  useEffect(() => {
    loadThemePreference().finally(() => setThemeReady(true));
  }, []);

  const ready = (fontsLoaded || !!fontError) && themeReady;
  if (!ready) return null;

  // GestureHandlerRootView must wrap the whole tree or gesture screens crash in Expo Go.
  return (
    <GestureHandlerRootView style={styles.root}>
      <ErrorBoundary>
        <SafeAreaProvider>
          <QueryClientProvider client={queryClient}>
            <KeyboardProvider>
              <ToastProvider>
                <AuthProvider>
                  <ThemedStack />
                </AuthProvider>
              </ToastProvider>
            </KeyboardProvider>
          </QueryClientProvider>
        </SafeAreaProvider>
      </ErrorBoundary>
    </GestureHandlerRootView>
  );
}

const styles = StyleSheet.create({
  root: {
    flex: 1,
  },
});
