import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { ActivityIndicator, FlatList, RefreshControl, ScrollView, View } from "react-native";

import { api, ROLE_LABELS, Role } from "@/src/api";
import { useSession } from "@/src/auth";
import { makeStyles, useTheme } from "@/src/theme";
import { Badge, Chip, EmptyState, ErrorState, NoAccess, ScreenHeader, Skeleton, space, T } from "@/src/ui";

type Ref = { id: string; name: string; role?: Role; type?: string } | null;
type Entry = {
  id: string;
  action: string;
  action_label: string;
  actor: Ref;
  target: Ref;
  before: Record<string, unknown> | null;
  after: Record<string, unknown> | null;
  meta: Record<string, unknown>;
  created_at_local: string;
};

const HIDDEN_KEYS = new Set(["manager_id", "additional_supervisor_ids"]);
const LABELS: Record<string, string> = {
  primary_supervisor: "Primary supervisor",
  additional_supervisors: "Additional supervisors",
  region_ids: "Regions",
  employee_code: "Employee code",
  must_change_password: "Must change password",
  enabled: "Enabled",
};

function fmt(v: unknown): string {
  if (v === null || v === undefined || v === "") return "—";
  if (typeof v === "boolean") return v ? "On" : "Off";
  if (Array.isArray(v)) {
    if (!v.length) return "None";
    return v.map((x) => (typeof x === "object" && x && "name" in x ? String((x as any).name) : String(x))).join(", ");
  }
  if (typeof v === "object" && v && "name" in v) return String((v as any).name ?? "—");
  if (typeof v === "string" && v in ROLE_LABELS) return ROLE_LABELS[v as Role];
  return String(v);
}

function Diff({ before, after }: { before: Entry["before"]; after: Entry["after"] }) {
  const keys = Array.from(new Set([...Object.keys(before ?? {}), ...Object.keys(after ?? {})])).filter((k) => !HIDDEN_KEYS.has(k));
  if (!keys.length) return null;
  return (
    <View style={{ gap: 2, marginTop: space.xs }}>
      {keys.map((k) => {
        const b = before?.[k];
        const a = after?.[k];
        const isIds = k === "region_ids";
        return (
          <T key={k} variant="caption" color="onSurfaceSecondary">
            <T variant="caption" color="muted">
              {LABELS[k] ?? k.replace(/_/g, " ")}:{" "}
            </T>
            {before ? `${isIds ? `${(b as unknown[] | undefined)?.length ?? 0} region(s)` : fmt(b)} → ` : ""}
            {isIds ? `${(a as unknown[] | undefined)?.length ?? 0} region(s)` : fmt(a)}
          </T>
        );
      })}
    </View>
  );
}

function Row({ e }: { e: Entry }) {
  const s = useStyles();
  const failure = e.action === "login.failure";
  const reason = e.meta?.reason ? String(e.meta.reason).replace(/_/g, " ") : null;
  return (
    <View style={s.row} testID={`audit-entry-${e.id}`}>
      <View style={s.dot} />
      <View style={{ flex: 1, minWidth: 0 }}>
        <View style={{ flexDirection: "row", alignItems: "center", gap: space.sm, flexWrap: "wrap" }}>
          <Badge label={e.action_label} tone={failure ? "error" : e.action.startsWith("login") ? "success" : "brand"} testID={`audit-entry-action-${e.id}`} />
          <T variant="caption" color="muted">
            {e.created_at_local}
          </T>
        </View>
        <T variant="bodyStrong" style={{ marginTop: space.xs }}>
          {e.actor?.name ?? (failure ? "Unknown" : "System")}
          <T color="muted"> → </T>
          {e.target?.name ?? "—"}
        </T>
        {reason || e.meta?.method ? (
          <T variant="caption" color="muted">
            {[e.meta?.method ? `via ${e.meta.method}` : null, reason].filter(Boolean).join(" · ")}
          </T>
        ) : null}
        <Diff before={e.before} after={e.after} />
      </View>
    </View>
  );
}

export default function Audit() {
  const { colors } = useTheme();
  const { capabilities } = useSession();
  const [action, setAction] = useState<string>("");
  const actions = useQuery({ queryKey: ["audit-actions"], queryFn: () => api<{ items: { key: string; label: string }[] }>("/audit/actions"), enabled: capabilities.view_audit });
  const q = useInfiniteQuery({
    enabled: capabilities.view_audit,
    queryKey: ["audit", action],
    initialPageParam: "" as string,
    queryFn: ({ pageParam }) =>
      api<{ items: Entry[]; next_before_id: string | null }>(
        `/audit?limit=40${action ? `&action=${action}` : ""}${pageParam ? `&before_id=${pageParam}` : ""}`,
      ),
    getNextPageParam: (last) => last.next_before_id ?? undefined,
    retry: false,
  });
  const items = q.data?.pages.flatMap((p) => p.items) ?? [];

  if (!capabilities.view_audit) return <NoAccess title="Audit log" />;

  return (
    <View style={{ flex: 1, backgroundColor: colors.surface }} testID="audit-screen">
      <ScreenHeader title="Audit log" subtitle="Newest first" back />
      <View style={{ height: 56, borderBottomWidth: 1, borderBottomColor: colors.divider }}>
        <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: space.sm, paddingHorizontal: space.lg, alignItems: "center" }}>
          <Chip label="All" selected={!action} onPress={() => setAction("")} testID="audit-filter-all" />
          {(actions.data?.items ?? []).map((a) => (
            <Chip key={a.key} label={a.label} selected={action === a.key} onPress={() => setAction(a.key)} testID={`audit-filter-${a.key}`} />
          ))}
        </ScrollView>
      </View>
      {q.isLoading ? (
        <View style={{ padding: space.lg, gap: space.sm }}>
          <Skeleton />
          <Skeleton />
          <Skeleton />
        </View>
      ) : q.error ? (
        <ErrorState message={(q.error as Error).message} onRetry={q.refetch} />
      ) : (
        <FlatList
          data={items}
          keyExtractor={(e) => e.id}
          renderItem={({ item }) => <Row e={item} />}
          contentContainerStyle={{ paddingHorizontal: space.lg, paddingTop: space.md, paddingBottom: space.xxl }}
          refreshControl={<RefreshControl refreshing={q.isRefetching && !q.isFetchingNextPage} onRefresh={() => { q.refetch(); }} tintColor={colors.brandPrimary} />}
          onEndReached={() => q.hasNextPage && !q.isFetchingNextPage && q.fetchNextPage()}
          onEndReachedThreshold={0.4}
          ListFooterComponent={q.isFetchingNextPage ? <ActivityIndicator color={colors.brandPrimary} style={{ margin: space.lg }} /> : undefined}
          ListEmptyComponent={<EmptyState icon="activity" title="No recent activity" testID="audit-empty" />}
          testID="audit-list"
        />
      )}
    </View>
  );
}

const useStyles = makeStyles((c) => ({
  row: { flexDirection: "row", gap: space.md, paddingVertical: space.md, borderBottomWidth: 1, borderBottomColor: c.divider },
  dot: { width: 8, height: 8, borderRadius: 4, backgroundColor: c.brandPrimary, marginTop: 8 },
}));
