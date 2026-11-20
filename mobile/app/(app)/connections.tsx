import { useQuery } from "@tanstack/react-query";
import * as WebBrowser from "expo-web-browser";
import { useEffect, useState } from "react";
import { ScrollView, Switch, View } from "react-native";
import { KeyboardAwareScrollView } from "react-native-keyboard-controller";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { api } from "@/src/api";
import { useTheme } from "@/src/theme";
import { useToast } from "@/src/toast";
import { Badge, Banner, Button, Card, Input, ScreenHeader, SectionTitle, space, T } from "@/src/ui";

type Wa = { available: boolean; phone: string | null; opt_in: boolean };
type Gc = { configured: boolean; connected: boolean; status: string; message: string | null; last_sync: string | null };

/** Per-user WhatsApp opt-in (REQ-381) and Google Calendar connect (REQ-384..387). */
export default function Connections() {
  const { colors } = useTheme();
  const insets = useSafeAreaInsets();
  const toast = useToast();
  const wa = useQuery({ queryKey: ["me-wa"], queryFn: () => api<Wa>("/me/whatsapp") });
  const gc = useQuery({ queryKey: ["me-gcal"], queryFn: () => api<Gc>("/me/google-calendar") });
  const [phone, setPhone] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  useEffect(() => {
    if (wa.data?.phone && !phone) setPhone(wa.data.phone);
  }, [wa.data?.phone]); // eslint-disable-line react-hooks/exhaustive-deps

  const setOptIn = async (v: boolean) => {
    setErr(null);
    setBusy("wa");
    try {
      await api("/me/whatsapp", { method: "PUT", body: { phone, opt_in: v } });
      wa.refetch();
      toast(v ? "WhatsApp messages turned on" : "WhatsApp messages turned off");
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Something went wrong");
    } finally {
      setBusy(null);
    }
  };
  const connect = async () => {
    setErr(null);
    setBusy("gc");
    try {
      const r = await api<{ auth_url: string }>("/me/google-calendar/connect", { method: "POST" });
      await WebBrowser.openBrowserAsync(r.auth_url);
      gc.refetch();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Something went wrong");
    } finally {
      setBusy(null);
    }
  };
  const disconnect = async () => {
    setBusy("gc");
    try {
      await api("/me/google-calendar/disconnect", { method: "POST" });
      gc.refetch();
      toast("Google Calendar disconnected");
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Something went wrong");
    } finally {
      setBusy(null);
    }
  };
  return (
    <View style={{ flex: 1, backgroundColor: colors.surface }} testID="connections-screen">
      <ScreenHeader title="Connections" subtitle="WhatsApp and Google Calendar" back />
      <KeyboardAwareScrollView bottomOffset={24} keyboardShouldPersistTaps="handled" contentContainerStyle={{ padding: space.lg, gap: space.xl, paddingBottom: insets.bottom + space.xxxl * 2 }}>
        {err ? <Banner message={err} testID="connections-error" /> : null}
        <View>
          <SectionTitle>WhatsApp</SectionTitle>
          <Card style={{ gap: space.md }} testID="whatsapp-card">
            {!wa.data?.available ? <Badge label="Not connected by your Admin yet" tone="neutral" testID="whatsapp-unavailable" /> : null}
            <Input label="WhatsApp number" value={phone} onChangeText={setPhone} keyboardType="phone-pad" placeholder="+91 98XXXXXXXX" testID="whatsapp-phone-input" />
            <View style={{ flexDirection: "row", alignItems: "center", gap: space.md }}>
              <T style={{ flex: 1 }}>I agree to receive FieldPilot messages on WhatsApp</T>
              <Switch value={!!wa.data?.opt_in} disabled={busy === "wa"} onValueChange={setOptIn} trackColor={{ true: colors.brandPrimary, false: colors.border }} testID="whatsapp-optin-switch" />
            </View>
            <T variant="caption" color="muted">Choose which categories use WhatsApp in Notifications.</T>
          </Card>
        </View>
        <View>
          <SectionTitle>Google Calendar</SectionTitle>
          <Card style={{ gap: space.md }} testID="gcal-card">
            <T color="muted">Your FieldPilot meetings are copied to your Google Calendar (one-way). Changes appear within a minute.</T>
            {gc.data?.message ? <Banner tone="warning" message={gc.data.message} testID="gcal-reconnect-message" /> : null}
            {gc.data?.connected ? (
              <>
                <Badge label="Connected" tone="success" testID="gcal-connected" />
                {gc.data.last_sync ? <T variant="caption" color="muted">Last sync {new Date(gc.data.last_sync).toLocaleString("en-IN")}</T> : null}
                <Button label="Disconnect" variant="danger" loading={busy === "gc"} onPress={disconnect} testID="gcal-disconnect-button" />
              </>
            ) : (
              <Button
                label={gc.data?.status === "expired" ? "Reconnect Google Calendar" : "Connect Google Calendar"}
                icon="calendar"
                loading={busy === "gc"}
                disabled={!gc.data?.configured}
                onPress={connect}
                testID="gcal-connect-button"
              />
            )}
            {gc.data && !gc.data.configured ? <T variant="caption" color="muted" testID="gcal-not-configured">Google Calendar isn't set up for your company yet.</T> : null}
          </Card>
        </View>
        <ScrollView />
      </KeyboardAwareScrollView>
    </View>
  );
}
