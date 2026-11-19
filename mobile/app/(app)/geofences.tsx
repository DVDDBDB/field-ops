import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useState } from "react";
import { Pressable, View } from "react-native";
import { KeyboardAwareScrollView } from "react-native-keyboard-controller";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { api, Person, RegionStat } from "@/src/api";
import MapView from "@/src/map/MapView";
import { SelectField } from "@/src/select";
import { useTheme } from "@/src/theme";
import { useToast } from "@/src/toast";
import { Badge, Banner, Button, Card, Chip, Input, radius, ScreenHeader, SectionTitle, space, T } from "@/src/ui";

type Fence = { id: string; name: string; type: string; type_label: string; lat: number; lng: number; radius_m: number; region_ids: string[]; assigned_user_ids: string[]; is_demo: boolean };
const TYPES = [
  { key: "office", label: "Office" },
  { key: "site", label: "Site" },
  { key: "work_area", label: "Work area" },
];

export default function Geofences() {
  const qc = useQueryClient();
  const toast = useToast();
  const insets = useSafeAreaInsets();
  const { colors } = useTheme();
  const list = useQuery({ queryKey: ["geofences"], queryFn: () => api<{ items: Fence[] }>("/geofences") });
  const settings = useQuery({ queryKey: ["tracking-settings"], queryFn: () => api<{ geofence_radius_m: number }>("/tracking/settings") });
  const regions = useQuery({ queryKey: ["regions"], queryFn: () => api<{ items: RegionStat[] }>("/regions") });
  const people = useQuery({ queryKey: ["users", "fe-picker"], queryFn: () => api<{ items: Person[] }>("/users?role=field_employee&limit=500") });
  const [name, setName] = useState("");
  const [type, setType] = useState("site");
  const [lat, setLat] = useState("");
  const [lng, setLng] = useState("");
  const [radiusM, setRadius] = useState("");
  const [search, setSearch] = useState("");
  const [results, setResults] = useState<{ name: string; address: string; lat: number; lng: number }[]>([]);
  const [regionIds, setRegionIds] = useState<string[]>([]);
  const [userIds, setUserIds] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [searchError, setSearchError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (settings.data && !radiusM) setRadius(String(settings.data.geofence_radius_m));
  }, [settings.data, radiusM]);

  const pick = useMemo(() => {
    const a = parseFloat(lat);
    const b = parseFloat(lng);
    return Number.isFinite(a) && Number.isFinite(b) ? { lat: a, lng: b, radius: Number(radiusM) || 150 } : null;
  }, [lat, lng, radiusM]);
  const fences = useMemo(
    () => (list.data?.items ?? []).map((g) => ({ id: g.id, lat: g.lat, lng: g.lng, radius: g.radius_m, name: g.name, color: g.type === "work_area" ? colors.info : colors.brandPrimary })),
    [list.data, colors],
  );

  const runSearch = async () => {
    setSearchError(null);
    try {
      setResults((await api<{ items: typeof results }>(`/places/search?q=${encodeURIComponent(search)}`)).items);
    } catch (e) {
      setSearchError(e instanceof Error ? e.message : "Search failed");
    }
  };

  const create = async () => {
    setError(null);
    setBusy(true);
    try {
      await api("/geofences", {
        method: "POST",
        body: { name, type, lat: parseFloat(lat), lng: parseFloat(lng), radius_m: Number(radiusM), region_ids: type === "work_area" ? regionIds : [], assigned_user_ids: type === "work_area" ? userIds : [] },
      });
      qc.invalidateQueries({ queryKey: ["geofences"] });
      toast("Geofence saved");
      setName("");
      setLat("");
      setLng("");
      setResults([]);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  };

  const remove = async (id: string) => {
    await api(`/geofences/${id}`, { method: "DELETE" });
    qc.invalidateQueries({ queryKey: ["geofences"] });
    toast("Geofence deleted");
  };

  return (
    <View style={{ flex: 1, backgroundColor: colors.surface }} testID="geofences-screen">
      <ScreenHeader title="Geofences" subtitle="Offices, sites and work areas" back />
      <KeyboardAwareScrollView bottomOffset={24} keyboardShouldPersistTaps="handled" contentContainerStyle={{ padding: space.lg, gap: space.lg, paddingBottom: insets.bottom + space.xl }}>
        <View style={{ height: 240, borderRadius: radius.lg, overflow: "hidden", borderWidth: 1, borderColor: colors.border }}>
          <MapView
            geofences={fences}
            pick={pick}
            onMapPress={(a, b) => {
              setLat(a.toFixed(6));
              setLng(b.toFixed(6));
            }}
            testID="geofence-map"
          />
        </View>
        <T variant="caption" color="muted">
          Tap the map to set the centre, search an address, or type latitude/longitude.
        </T>
        <SectionTitle>New geofence</SectionTitle>
        {error ? <Banner message={error} testID="geofence-error-message" /> : null}
        <Input label="Name" testID="geofence-name-input" value={name} onChangeText={setName} placeholder="e.g. Andheri Office" />
        <View style={{ flexDirection: "row", gap: space.sm }}>
          {TYPES.map((t) => (
            <Chip key={t.key} label={t.label} selected={type === t.key} onPress={() => setType(t.key)} testID={`geofence-type-${t.key}`} />
          ))}
        </View>
        <View style={{ flexDirection: "row", gap: space.sm, alignItems: "flex-end" }}>
          <View style={{ flex: 1 }}>
            <Input label="Address search" testID="geofence-address-input" value={search} onChangeText={setSearch} placeholder="e.g. Andheri East, Mumbai" onSubmitEditing={runSearch} />
          </View>
          <Button label="Search" compact variant="secondary" onPress={runSearch} testID="geofence-address-search-button" style={{ marginBottom: 4 }} />
        </View>
        {searchError ? <Banner tone="warning" message={searchError} testID="geofence-search-error" /> : null}
        {results.map((r, i) => (
          <Pressable key={i} testID={`geofence-search-result-${i}`} onPress={() => { setLat(r.lat.toFixed(6)); setLng(r.lng.toFixed(6)); if (!name) setName(r.name); setResults([]); }} style={{ padding: space.md, borderRadius: radius.md, backgroundColor: colors.surfaceSecondary, borderWidth: 1, borderColor: colors.border }}>
            <T variant="bodyStrong">{r.name}</T>
            <T variant="caption" color="muted">{r.address}</T>
          </Pressable>
        ))}
        <View style={{ flexDirection: "row", gap: space.sm }}>
          <View style={{ flex: 1 }}>
            <Input label="Latitude" testID="geofence-lat-input" value={lat} onChangeText={setLat} keyboardType="numbers-and-punctuation" placeholder="19.1197" />
          </View>
          <View style={{ flex: 1 }}>
            <Input label="Longitude" testID="geofence-lng-input" value={lng} onChangeText={setLng} keyboardType="numbers-and-punctuation" placeholder="72.8468" />
          </View>
        </View>
        <Input label="Radius (m)" testID="geofence-radius-input" value={radiusM} onChangeText={setRadius} keyboardType="number-pad" hint="Between 50 m and 50 km" />
        {type === "work_area" ? (
          <>
            <SelectField label="Assign to regions" placeholder="None" testID="geofence-regions-select" multiple options={(regions.data?.items ?? []).map((r) => ({ value: r.id, label: r.name }))} value={regionIds} onChange={setRegionIds} />
            <SelectField label="Assign to employees" placeholder="None" testID="geofence-users-select" multiple options={(people.data?.items ?? []).map((p) => ({ value: p.id, label: p.name }))} value={userIds} onChange={setUserIds} />
          </>
        ) : null}
        <Button label="Save geofence" icon="check" testID="geofence-save-button" loading={busy} onPress={create} />

        <SectionTitle>{`Saved (${list.data?.items.length ?? 0})`}</SectionTitle>
        {(list.data?.items ?? []).map((g) => (
          <Card key={g.id} testID={`geofence-row-${g.id}`}>
            <View style={{ flexDirection: "row", alignItems: "center", gap: space.sm }}>
              <View style={{ flex: 1, minWidth: 0 }}>
                <T variant="bodyStrong" numberOfLines={2}>{g.name}</T>
                <T variant="caption" color="muted">
                  {g.type_label} · {g.radius_m >= 1000 ? `${(g.radius_m / 1000).toFixed(1)} km` : `${g.radius_m} m`} · {g.lat.toFixed(4)}, {g.lng.toFixed(4)}
                </T>
              </View>
              {g.is_demo ? <Badge label="Demo" tone="demo" /> : null}
              <Button label="Delete" compact variant="danger" onPress={() => remove(g.id)} testID={`geofence-delete-${g.id}`} />
            </View>
          </Card>
        ))}
      </KeyboardAwareScrollView>
    </View>
  );
}
