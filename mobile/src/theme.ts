// Design tokens (from /app/design_guidelines.json) + Light/Dark/System preference.
// Components read colors via useTheme() or makeStyles(); never write literals.

import { useMemo, useSyncExternalStore } from "react";
import { Appearance, StyleSheet, useColorScheme } from "react-native";

import { storage } from "@/src/utils/storage";

export type ColorScheme = "light" | "dark";
export type ThemePreference = "system" | "light" | "dark";

const light = {
  surface: "#F8F9F7",
  onSurface: "#1A1D1A",
  surfaceSecondary: "#FFFFFF",
  onSurfaceSecondary: "#1A1D1A",
  surfaceTertiary: "#F0F2EF",
  onSurfaceTertiary: "#4D544F",
  surfaceInverse: "#1A1D1A",
  onSurfaceInverse: "#FFFFFF",
  muted: "#666C67",

  brand: "#2B4232",
  onBrand: "#FFFFFF",
  brandPrimary: "#2B4232",
  onBrandPrimary: "#FFFFFF",
  brandSecondary: "#E5EAE6",
  onBrandSecondary: "#2B4232",
  brandTertiary: "#F0F4F1",
  onBrandTertiary: "#2B4232",

  success: "#306E45",
  onSuccess: "#FFFFFF",
  warning: "#996914",
  onWarning: "#FFFFFF",
  error: "#9E3333",
  onError: "#FFFFFF",
  info: "#4D544F",
  onInfo: "#FFFFFF",

  border: "#E3E5E2",
  borderStrong: "#BFC4BD",
  divider: "#E8EAE6",

  // extras
  backdrop: "rgba(10,18,13,0.45)",
  shadow: "#0A120D",
  errorSoft: "#F7E9E9",
  warningSoft: "#F6EEDC",
  successSoft: "#E6F0E9",
  // visit priority / status accents
  accent: "#2F5E8C",
  orange: "#B4541E",
};

export type ThemeColors = typeof light;

const dark: ThemeColors = {
  surface: "#121412",
  onSurface: "#E3E5E2",
  surfaceSecondary: "#1C1F1C",
  onSurfaceSecondary: "#E3E5E2",
  surfaceTertiary: "#252926",
  onSurfaceTertiary: "#A2A8A4",
  surfaceInverse: "#E3E5E2",
  onSurfaceInverse: "#121412",
  muted: "#8B938D",

  brand: "#8DB295",
  onBrand: "#0A120D",
  brandPrimary: "#8DB295",
  onBrandPrimary: "#0A120D",
  brandSecondary: "#2B4232",
  onBrandSecondary: "#8DB295",
  brandTertiary: "#1A261D",
  onBrandTertiary: "#8DB295",

  success: "#4CAF50",
  onSuccess: "#0A120D",
  warning: "#FFC107",
  onWarning: "#0A120D",
  error: "#E57373",
  onError: "#0A120D",
  info: "#A2A8A4",
  onInfo: "#0A120D",

  border: "#303632",
  borderStrong: "#4A534D",
  divider: "#272B28",

  backdrop: "rgba(0,0,0,0.6)",
  shadow: "#000000",
  errorSoft: "#3A2222",
  warningSoft: "#3A3018",
  successSoft: "#1E3222",
  accent: "#82AEDB",
  orange: "#F0955B",
};

export const defaultScheme = "light" satisfies ColorScheme;
export const themes: { light: ThemeColors; dark: ThemeColors } = { light, dark };

// ---- Preference store (persisted) ----
const PREF_KEY = "theme_pref";
let preference: ThemePreference = "system";
const listeners = new Set<() => void>();

export function setColorScheme(scheme: ColorScheme | null) {
  Appearance.setColorScheme?.(scheme ?? "unspecified");
}

export function setThemePreference(pref: ThemePreference) {
  preference = pref;
  setColorScheme(pref === "system" ? null : pref);
  storage.setItem(PREF_KEY, pref);
  listeners.forEach((l) => l());
}

export async function loadThemePreference() {
  const saved = (await storage.getItem(PREF_KEY, "system" as string)) as string | null;
  if (saved === "light" || saved === "dark" || saved === "system") {
    preference = saved;
    setColorScheme(saved === "system" ? null : saved);
    listeners.forEach((l) => l());
  }
}

export function useThemePreference(): ThemePreference {
  return useSyncExternalStore(
    (cb) => {
      listeners.add(cb);
      return () => listeners.delete(cb);
    },
    () => preference,
    () => preference,
  );
}

export function useTheme(): { scheme: ColorScheme; colors: ThemeColors } {
  const system = useColorScheme();
  const pref = useThemePreference();
  const scheme: ColorScheme = pref === "system" ? (system === "dark" ? "dark" : "light") : pref;
  return { scheme, colors: themes[scheme] };
}

export function makeStyles<T extends StyleSheet.NamedStyles<T> | StyleSheet.NamedStyles<any>>(
  factory: (colors: ThemeColors) => T & StyleSheet.NamedStyles<any>,
): () => T {
  return function useStyles(): T {
    const { colors } = useTheme();
    return useMemo(() => StyleSheet.create(factory(colors)), [colors]);
  };
}
