import { useQuery } from "@tanstack/react-query";
import { useLocalSearchParams, useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { FlatList, Pressable, RefreshControl, ScrollView, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { api, Person, RegionStat, Role } from "@/src/api";
import { useSession } from "@/src/auth";
import { PersonRow, SearchBox } from "@/src/people";
import { useTheme } from "@/src/theme";
import { Chip, EmptyState, ErrorState, Icon, radius, Skeleton, space, T } from "@/src/ui";

type Filter = { key: string; label: string; role?: Role; status?: "inactive" };

const FILTERS: Filter[] = [
  { key: "all", label: "All" },
  { key: "field_employee", label: "Field employees", role: "field_employee" },
  { key: "supervisor", label: "Supervisors", role: "supervisor" },
  { key: "regional_manager", label: "Regional managers", role: "regional_manager" },
  { key: "admin", label: "Admins", role: "admin" },
  { key: "super_admin", label: "Super admins", role: "super_admin" },
  { key: "inactive", label: "Inactive", status: "inactive" },
];

const VISIBLE_FILTERS: Record<Role, string[]> = {
  super_admin: FILTERS.map((f) => f.key),
  admin: FILTERS.map((f) => f.key),
  regional_manager: ["all", "field_employee", "supervisor", "inactive"],
  supervisor: ["all", "inactive"],
  field_employee: ["all"],
};

export default function People() {
  const { user, capabilities } = useSession();
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const { colors } = useTheme();
  const params = useLocalSearchParams<{ region?: string }>();
  const [q, setQ] = useState("");
  const [dq, setDq] = useState("");
  const [filter, setFilter] = useState("all");
  const [region, setRegion] = useState<string | undefined>(params.region);

  useEffect(() => setRegion(params.region), [params.region]);
  useEffect(() => {
    const t = setTimeout(() => setDq(q.trim()), 250);
    return () => clearTimeout(t);
  }, [q]);

  const f = FILTERS.find((x) => x.key === filter)!;
  const qs = new URLSearchParams();
  if (dq) qs.set("q", dq);
  if (f.role) qs.set("role", f.role);
  qs.set("status", f.status ?? "active");
  if (region) qs.set("region_id", region);

  const { data, isLoading, error, refetch, isRefetching } = useQuery({
    queryKey: ["users", qs.toString()],
    queryFn: () => api<{ items: Person[]; count: number }>(`/users?${qs.toString()}`),
  });
  const regions = useQuery({ queryKey: ["regions"], queryFn: () => api<{ items: RegionStat[] }>("/regions") });
  const regionName = regions.data?.items.find((r) => r.id === region)?.name;

  return (
    <View style={{ flex: 1, backgroundColor: colors.surface }} testID="people-screen">
      <View style={{ paddingTop: insets.top + space.sm, paddingHorizontal: space.lg, backgroundColor: colors.surface, borderBottomWidth: 1, borderBottomColor: colors.divider }}>
        <View style={{ flexDirection: "row", alignItems: "center", minHeight: 44 }}>
          <T variant="title" style={{ flex: 1 }}>
            {user.role === "supervisor" ? "My team" : "People"}
          </T>
          <T variant="caption" color="muted" testID="people-count">
            {data ? `${data.count} shown` : ""}
          </T>
        </View>
        <View style={{ marginTop: space.sm }}>
          <SearchBox value={q} onChangeText={setQ} placeholder="Search name, email or code" testID="people-search-input" />
        </View>
        <ScrollView
          horizontal
          showsHorizontalScrollIndicator={false}
          style={{ height: 56, marginHorizontal: -space.lg }}
          contentContainerStyle={{ gap: space.sm, paddingHorizontal: space.lg, alignItems: "center" }}
        >
          {region ? (
            <Pressable
              testID="people-region-filter-clear"
              onPress={() => {
                setRegion(undefined);
                router.setParams({ region: undefined });
              }}
              style={{ height: 36, flexShrink: 0, flexDirection: "row", alignItems: "center", gap: space.xs, paddingHorizontal: space.md, borderRadius: radius.pill, backgroundColor: colors.brandSecondary }}
            >
              <T variant="bodyStrong" color="onBrandSecondary">
                {regionName ?? "Region"}
              </T>
              <Icon name="x" size={14} color="onBrandSecondary" />
            </Pressable>
          ) : null}
          {FILTERS.filter((x) => VISIBLE_FILTERS[user.role].includes(x.key)).map((x) => (
            <Chip key={x.key} label={x.label} selected={filter === x.key} onPress={() => setFilter(x.key)} testID={`people-filter-${x.key}`} />
          ))}
        </ScrollView>
      </View>

      {isLoading ? (
        <View style={{ padding: space.lg, gap: space.sm }}>
          <Skeleton />
          <Skeleton />
          <Skeleton />
        </View>
      ) : error ? (
        <ErrorState message={(error as Error).message} onRetry={refetch} />
      ) : (
        <FlatList
          data={data?.items ?? []}
          keyExtractor={(p) => p.id}
          contentContainerStyle={{ padding: space.lg, gap: space.sm, paddingBottom: space.xxxl + space.xxl }}
          refreshControl={<RefreshControl refreshing={isRefetching} onRefresh={() => { refetch(); }} tintColor={colors.brandPrimary} />}
          renderItem={({ item }) => <PersonRow person={item} onPress={() => router.push(`/person/${item.id}`)} />}
          ListEmptyComponent={<EmptyState icon="users" title="No people found" body={q ? "Try a different search." : "No one matches this filter."} testID="people-empty" />}
        />
      )}

      {capabilities.add_user ? (
        <Pressable
          testID="people-add-person-fab"
          onPress={() => router.push("/person-form")}
          style={({ pressed }) => ({
            position: "absolute",
            right: space.lg,
            bottom: space.lg,
            height: 54,
            paddingHorizontal: space.lg + 2,
            borderRadius: 27,
            backgroundColor: colors.brandPrimary,
            flexDirection: "row",
            alignItems: "center",
            gap: space.sm,
            shadowColor: colors.shadow,
            shadowOpacity: 0.2,
            shadowRadius: 10,
            shadowOffset: { width: 0, height: 4 },
            elevation: 5,
            transform: [{ scale: pressed ? 0.96 : 1 }],
          })}
        >
          <Icon name="user-plus" size={18} color="onBrandPrimary" />
          <T variant="bodyStrong" color="onBrandPrimary">
            Add person
          </T>
        </Pressable>
      ) : null}
    </View>
  );
}
