// Profile card to set the employee's home base (used as a day-plan start point).
import { useQuery, useQueryClient } from "@tanstack/react-query";
import * as Location from "expo-location";
import { useState } from "react";
import { Linking, View } from "react-native";

import { api } from "@/src/api";
import { useToast } from "@/src/toast";
import { Banner, Button, Card, Input, SectionTitle, space, T } from "@/src/ui";

type HB = { lat: number; lng: number; address: string } | null;

export function HomeBaseCard() {
  const qc = useQueryClient();
  const toast = useToast();
  const q = useQuery({ queryKey: ["home-base"], queryFn: () => api<{ home_base: HB }>("/me/home-base") });
  const [address, setAddress] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [blocked, setBlocked] = useState(false);
  const hb = q.data?.home_base ?? null;

  const save = async () => {
    setBusy(true);
    setError(null);
    try {
      let perm = await Location.getForegroundPermissionsAsync();
      if (!perm.granted && perm.canAskAgain) perm = await Location.requestForegroundPermissionsAsync();
      if (!perm.granted) {
        setBlocked(!perm.canAskAgain);
        setError("Location access is needed to set your home base from where you are now.");
        return;
      }
      const pos = await Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.High });
      await api("/me/home-base", { method: "PUT", body: { lat: pos.coords.latitude, lng: pos.coords.longitude, address: address ?? hb?.address ?? "" } });
      qc.invalidateQueries({ queryKey: ["home-base"] });
      qc.invalidateQueries({ queryKey: ["plan"] });
      toast("Home base saved");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  };

  return (
    <View testID="home-base-section">
      <SectionTitle>Home base</SectionTitle>
      <Card style={{ gap: space.md }}>
        <T color="onSurfaceSecondary" testID="home-base-value">
          {hb ? hb.address || `Saved location (${hb.lat.toFixed(4)}, ${hb.lng.toFixed(4)})` : "Not set. Day plans can start from your home base once it is saved."}
        </T>
        <Input label="Label or address" value={address ?? hb?.address ?? ""} onChangeText={setAddress} placeholder="e.g. Home, Andheri East" testID="home-base-address-input" />
        {error ? <Banner message={error} testID="home-base-error" /> : null}
        {blocked ? <Button label="Open Settings" variant="outline" onPress={() => Linking.openSettings()} testID="home-base-open-settings" /> : null}
        <Button label="Use my current location" icon="map-pin" loading={busy} onPress={save} testID="home-base-save-button" />
      </Card>
    </View>
  );
}
