import { useEffect, useState } from "react";
import { Pressable, View } from "react-native";

import { api, ApiError } from "@/src/api";
import { useTheme } from "@/src/theme";
import { currentFix } from "@/src/tracking/provider";
import { Banner, Button, Icon, Input, radius, space, T } from "@/src/ui";

export const NO_LOCATION = "Add a map location for this site";
export type SiteForm = { name: string; address: string; lat: string; lng: string; radius_m: string };
export const emptySite = (radiusM?: number): SiteForm => ({ name: "", address: "", lat: "", lng: "", radius_m: radiusM ? String(radiusM) : "" });

export function siteBody(f: SiteForm) {
  const lat = f.lat.trim() === "" ? null : Number(f.lat);
  const lng = f.lng.trim() === "" ? null : Number(f.lng);
  if (lat == null || lng == null || Number.isNaN(lat) || Number.isNaN(lng)) throw new Error(NO_LOCATION);
  return { name: f.name.trim(), address: f.address.trim(), lat, lng, radius_m: f.radius_m ? Number(f.radius_m) : undefined };
}

type Suggestion = { name: string; address: string; lat: number; lng: number };

/** Site fields: Places suggestions via the backend proxy, with manual lat/lng and "Use my current location" fallback. */
export function SiteFields({ value, onChange, error }: { value: SiteForm; onChange: (v: SiteForm) => void; error?: string | null }) {
  const { colors } = useTheme();
  const [items, setItems] = useState<Suggestion[]>([]);
  const [unavailable, setUnavailable] = useState<string | null>(null);
  const [typed, setTyped] = useState(false);
  const [locating, setLocating] = useState(false);
  const [locError, setLocError] = useState<string | null>(null);
  const set = (k: keyof SiteForm) => (v: string) => onChange({ ...value, [k]: v });

  useEffect(() => {
    const q = value.address.trim();
    if (!typed || q.length < 3 || unavailable) {
      setItems([]);
      return;
    }
    const t = setTimeout(async () => {
      try {
        const r = await api<{ items: Suggestion[] }>(`/places/suggest?q=${encodeURIComponent(q)}`);
        setItems(r.items);
      } catch (e) {
        if (e instanceof ApiError && e.status === 503) setUnavailable(e.message);
        setItems([]);
      }
    }, 350);
    return () => clearTimeout(t);
  }, [value.address, typed, unavailable]);

  const useMine = async () => {
    setLocError(null);
    setLocating(true);
    try {
      const loc = await currentFix();
      onChange({ ...value, lat: loc.coords.latitude.toFixed(6), lng: loc.coords.longitude.toFixed(6) });
    } catch (e) {
      setLocError(e instanceof Error ? e.message : "Couldn't get your location");
    } finally {
      setLocating(false);
    }
  };

  return (
    <View style={{ gap: space.md }}>
      <Input label="Site name" value={value.name} onChangeText={set("name")} placeholder="e.g. Head office" testID="site-name-input" />
      <View style={{ gap: space.xs }}>
        <Input
          label="Address"
          value={value.address}
          onChangeText={(v) => {
            setTyped(true);
            set("address")(v);
          }}
          placeholder="Start typing to search"
          testID="site-address-input"
          hint={unavailable ?? undefined}
        />
        {items.length ? (
          <View style={{ borderWidth: 1, borderColor: colors.border, borderRadius: radius.md, backgroundColor: colors.surfaceSecondary, overflow: "hidden" }} testID="site-address-suggestions">
            {items.map((s, i) => (
              <Pressable
                key={`${s.lat}-${s.lng}-${i}`}
                testID={`site-address-suggestion-${i}`}
                onPress={() => {
                  setTyped(false);
                  setItems([]);
                  onChange({ ...value, name: value.name || s.name, address: s.address, lat: s.lat.toFixed(6), lng: s.lng.toFixed(6) });
                }}
                style={({ pressed }) => ({ padding: space.md, gap: 2, borderTopWidth: i ? 1 : 0, borderTopColor: colors.divider, backgroundColor: pressed ? colors.surfaceTertiary : "transparent" })}
              >
                <T variant="bodyStrong" numberOfLines={1}>
                  {s.name}
                </T>
                <T variant="caption" color="muted" numberOfLines={2}>
                  {s.address}
                </T>
              </Pressable>
            ))}
          </View>
        ) : null}
      </View>
      <View style={{ flexDirection: "row", gap: space.sm }}>
        <View style={{ flex: 1 }}>
          <Input label="Latitude" value={value.lat} onChangeText={set("lat")} placeholder="18.5204" keyboardType="numbers-and-punctuation" testID="site-lat-input" />
        </View>
        <View style={{ flex: 1 }}>
          <Input label="Longitude" value={value.lng} onChangeText={set("lng")} placeholder="73.8567" keyboardType="numbers-and-punctuation" testID="site-lng-input" />
        </View>
      </View>
      <Button label="Use my current location" variant="outline" icon="crosshair" loading={locating} onPress={useMine} testID="site-use-location-button" />
      {locError ? <Banner message={locError} testID="site-location-error" /> : null}
      <Input label="Site radius (metres)" value={value.radius_m} onChangeText={set("radius_m")} keyboardType="number-pad" testID="site-radius-input" hint="Arrival must be within this distance" />
      {error ? (
        <View style={{ flexDirection: "row", gap: space.sm, alignItems: "center" }}>
          <Icon name="map-pin" size={16} color="error" />
          <T variant="bodyStrong" color="error" testID="site-location-required-message">
            {error}
          </T>
        </View>
      ) : null}
    </View>
  );
}
