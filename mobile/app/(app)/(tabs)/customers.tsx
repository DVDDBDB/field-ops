import { useQuery } from "@tanstack/react-query";
import { useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { FlatList, Pressable, RefreshControl, ScrollView, View } from "react-native";

import { api } from "@/src/api";
import { useSession } from "@/src/auth";
import { SearchBox } from "@/src/people";
import { SelectField } from "@/src/select";
import { useTheme } from "@/src/theme";
import { STATUS_TONE } from "@/src/visits/types";
import { Badge, Button, Chip, EmptyState, ErrorState, Icon, IconButton, radius, ScreenHeader, Sheet, Skeleton, space, T } from "@/src/ui";

export type CustomerMeta = {
  categories: string[];
  statuses: { key: string; label: string }[];
  tags: string[];
  employees: { id: string; name: string }[];
  supervisors: { id: string; name: string; role: string }[];
  regions: { id: string; name: string }[];
  can_manage_categories: boolean;
  default_radius_m: number;
};
type Row = {
  id: string;
  name: string;
  category: string;
  status: string;
  status_label: string;
  tags: string[];
  assigned_employee: { id: string; name: string };
  region: { id: string; name: string } | null;
  address: string;
  missing_location: boolean;
  is_demo: boolean;
};


export default function Customers() {
  const router = useRouter();
  const { capabilities } = useSession();
  const { colors } = useTheme();
  const manager = capabilities.view_people;
  const [text, setText] = useState("");
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const [f, setF] = useState({ category: "", tag: "", employee: "", region: "" });
  const [sheet, setSheet] = useState(false);
  useEffect(() => {
    const t = setTimeout(() => setQ(text.trim()), 200);
    return () => clearTimeout(t);
  }, [text]);
  const meta = useQuery({ queryKey: ["customers-meta"], queryFn: () => api<CustomerMeta>("/customers/meta") });
  const params = new URLSearchParams(Object.entries({ q, status, ...f }).filter(([, v]) => v) as [string, string][]).toString();
  const list = useQuery({ queryKey: ["customers", params], queryFn: () => api<{ count: number; items: Row[] }>(`/customers?${params}`), placeholderData: (p) => p });
  const active = Object.values(f).filter(Boolean).length;
  const m = meta.data;

  return (
    <View style={{ flex: 1, backgroundColor: colors.surface }} testID="customers-screen">
      <ScreenHeader
        title="Customers"
        back={manager}
        right={
          <View style={{ flexDirection: "row", gap: space.sm }}>
            {m?.can_manage_categories ? <IconButton icon="tag" label="Categories" onPress={() => router.push("/categories")} testID="customers-categories-button" /> : null}
            <IconButton icon="plus" label="Add customer" onPress={() => router.push("/customer-form")} testID="customers-add-button" />
          </View>
        }
      />
      <View style={{ paddingHorizontal: space.lg, paddingTop: space.md }}>
        <SearchBox value={text} onChangeText={setText} placeholder="Search name, tag, address, contact" testID="customers-search-input" />
      </View>
      <View style={{ height: 56 }}>
        <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: space.sm, paddingHorizontal: space.lg, alignItems: "center" }}>
          <Chip label={active ? `Filters (${active})` : "Filters"} selected={active > 0} onPress={() => setSheet(true)} testID="customers-filters-button" />
          <Chip label="All" selected={!status} onPress={() => setStatus("")} testID="customers-status-all" />
          {(m?.statuses ?? []).map((s) => (
            <Chip key={s.key} label={s.label} selected={status === s.key} onPress={() => setStatus(s.key)} testID={`customers-status-${s.key}`} />
          ))}
        </ScrollView>
      </View>
      <View style={{ paddingHorizontal: space.lg, paddingBottom: space.sm, borderBottomWidth: 1, borderBottomColor: colors.divider }}>
        <T variant="caption" color="muted" testID="customers-result-count">
          {list.data ? `${list.data.count} ${list.data.count === 1 ? "customer" : "customers"}` : " "}
        </T>
      </View>
      {list.isLoading ? (
        <View style={{ padding: space.lg, gap: space.sm }}>
          <Skeleton />
          <Skeleton />
          <Skeleton />
        </View>
      ) : list.error ? (
        <ErrorState message={(list.error as Error).message} onRetry={() => list.refetch()} />
      ) : (
        <FlatList
          data={list.data?.items ?? []}
          keyExtractor={(c) => c.id}
          keyboardShouldPersistTaps="handled"
          contentContainerStyle={{ padding: space.lg, gap: space.sm, paddingBottom: space.xl }}
          refreshControl={<RefreshControl refreshing={list.isRefetching && !list.isPlaceholderData} onRefresh={() => { list.refetch(); }} tintColor={colors.brandPrimary} />}
          ListEmptyComponent={<EmptyState icon="briefcase" title={q || status || active ? "No matching customers" : "No customers yet"} body={q || status || active ? "Try different filters." : "Customers assigned to you appear here."} testID="customers-empty" />}
          renderItem={({ item }) => (
            <Pressable onPress={() => router.push(`/customer/${item.id}`)} testID={`customer-row-${item.id}`} style={({ pressed }) => ({ padding: space.md, gap: 6, borderRadius: radius.lg, backgroundColor: colors.surfaceSecondary, borderWidth: 1, borderColor: colors.border, opacity: pressed ? 0.75 : 1 })}>
              <View style={{ flexDirection: "row", alignItems: "center", gap: space.sm }}>
                <T variant="bodyStrong" numberOfLines={1} style={{ flex: 1 }} testID={`customer-name-${item.id}`}>
                  {item.name}
                </T>
                {item.is_demo ? <Badge label="Demo" tone="demo" /> : null}
                <Badge label={item.status_label} tone={STATUS_TONE[item.status]} testID={`customer-status-${item.id}`} />
              </View>
              <T variant="caption" color="muted" numberOfLines={1}>
                {[item.category, item.assigned_employee.name, item.region?.name].filter(Boolean).join(" · ")}
              </T>
              {item.address ? (
                <View style={{ flexDirection: "row", gap: 6, alignItems: "center" }}>
                  <Icon name="map-pin" size={13} color="muted" />
                  <T variant="caption" color="onSurfaceSecondary" numberOfLines={1} style={{ flex: 1 }}>
                    {item.address}
                  </T>
                </View>
              ) : null}
              {item.tags.length ? (
                <T variant="caption" color="brandPrimary" numberOfLines={1}>
                  {item.tags.map((t) => `#${t}`).join("  ")}
                </T>
              ) : null}
            </Pressable>
          )}
        />
      )}
      <Sheet visible={sheet} onClose={() => setSheet(false)} title="Filter customers" testID="customers-filter-sheet">
        <ScrollView contentContainerStyle={{ gap: space.md }}>
          <SelectField label="Category" placeholder="Any category" options={[{ value: "", label: "Any category" }, ...(m?.categories ?? []).map((c) => ({ value: c, label: c }))]} value={[f.category]} onChange={(v) => setF({ ...f, category: v[0] ?? "" })} testID="customers-filter-category" />
          <SelectField label="Tag" placeholder="Any tag" options={[{ value: "", label: "Any tag" }, ...(m?.tags ?? []).map((t) => ({ value: t, label: `#${t}` }))]} value={[f.tag]} onChange={(v) => setF({ ...f, tag: v[0] ?? "" })} testID="customers-filter-tag" />
          {manager ? (
            <SelectField label="Assigned employee" placeholder="Anyone" options={[{ value: "", label: "Anyone" }, ...(m?.employees ?? []).map((e) => ({ value: e.id, label: e.name }))]} value={[f.employee]} onChange={(v) => setF({ ...f, employee: v[0] ?? "" })} testID="customers-filter-employee" />
          ) : null}
          {(m?.regions ?? []).length ? (
            <SelectField label="Region" placeholder="Any region" options={[{ value: "", label: "Any region" }, ...(m?.regions ?? []).map((r) => ({ value: r.id, label: r.name }))]} value={[f.region]} onChange={(v) => setF({ ...f, region: v[0] ?? "" })} testID="customers-filter-region" />
          ) : null}
          <View style={{ flexDirection: "row", gap: space.sm }}>
            <Button label="Clear" variant="outline" onPress={() => setF({ category: "", tag: "", employee: "", region: "" })} testID="customers-filter-clear" style={{ flex: 1 }} />
            <Button label="Show results" onPress={() => setSheet(false)} testID="customers-filter-apply" style={{ flex: 1 }} />
          </View>
        </ScrollView>
      </Sheet>
    </View>
  );
}
