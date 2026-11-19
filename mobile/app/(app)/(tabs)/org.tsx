import { useQuery } from "@tanstack/react-query";
import { useRouter } from "expo-router";
import { memo, useState } from "react";
import { Pressable, RefreshControl, ScrollView, View } from "react-native";

import { api, Role } from "@/src/api";
import { useTheme } from "@/src/theme";
import { Badge, Button, ErrorState, Icon, radius, ScreenHeader, Skeleton, space, T } from "@/src/ui";

type Node = {
  id: string;
  name: string;
  role: Role;
  role_label: string;
  employee_code: string | null;
  regions: string[];
  is_demo: boolean;
  relation: "primary" | "additional";
  team_count: number;
  children: Node[];
};

function collectIds(nodes: Node[], out: Set<string>) {
  nodes.forEach((n) => {
    if (n.children.length) {
      out.add(n.id);
      collectIds(n.children, out);
    }
  });
  return out;
}

const TreeNode = memo(function TreeNode({
  node,
  depth,
  expanded,
  toggle,
  path,
}: {
  node: Node;
  depth: number;
  expanded: Set<string>;
  toggle: (key: string) => void;
  path: string;
}) {
  const router = useRouter();
  const { colors } = useTheme();
  const key = `${path}/${node.id}`;
  const open = expanded.has(key);
  const hasKids = node.children.length > 0;
  return (
    <View>
      <View
        style={{
          flexDirection: "row",
          alignItems: "center",
          marginLeft: depth * 16,
          borderLeftWidth: depth ? 2 : 0,
          borderLeftColor: colors.divider,
          paddingLeft: depth ? space.sm : 0,
        }}
      >
        <Pressable
          testID={`org-toggle-${node.id}${node.relation === "additional" ? "-additional" : ""}`}
          onPress={() => hasKids && toggle(key)}
          hitSlop={6}
          style={{ width: 32, height: 44, alignItems: "center", justifyContent: "center" }}
        >
          {hasKids ? <Icon name={open ? "chevron-down" : "chevron-right"} size={18} color="onSurfaceTertiary" /> : <Icon name="minus" size={12} color="borderStrong" />}
        </Pressable>
        <Pressable
          testID={`org-node-${node.id}${node.relation === "additional" ? "-additional" : ""}`}
          onPress={() => router.push(`/person/${node.id}`)}
          style={({ pressed }) => ({
            flex: 1,
            minWidth: 0,
            paddingVertical: space.sm,
            paddingHorizontal: space.md,
            marginVertical: 3,
            borderRadius: radius.md,
            backgroundColor: colors.surfaceSecondary,
            borderWidth: 1,
            borderColor: colors.border,
            opacity: pressed ? 0.75 : 1,
          })}
        >
          <View style={{ flexDirection: "row", alignItems: "center", gap: space.sm }}>
            <T variant="bodyStrong" numberOfLines={1} style={{ flex: 1 }}>
              {node.name}
            </T>
            {node.role !== "field_employee" ? (
              <View testID={`org-team-count-${node.id}`} style={{ minWidth: 28, height: 24, paddingHorizontal: space.sm, borderRadius: 12, backgroundColor: colors.brandSecondary, alignItems: "center", justifyContent: "center" }}>
                <T variant="label" color="onBrandSecondary">
                  {node.team_count}
                </T>
              </View>
            ) : null}
          </View>
          <View style={{ flexDirection: "row", alignItems: "center", gap: space.xs, flexWrap: "wrap", marginTop: 2 }}>
            <T variant="caption" color="muted" numberOfLines={1} style={{ flexShrink: 1 }}>
              {[node.role_label, node.regions.join(", ")].filter(Boolean).join(" · ")}
            </T>
            {node.relation === "additional" ? <Badge label="Additional" tone="brand" /> : null}
          </View>
        </Pressable>
      </View>
      {open
        ? node.children.map((c) => <TreeNode key={`${c.id}-${c.relation}`} node={c} depth={depth + 1} expanded={expanded} toggle={toggle} path={key} />)
        : null}
    </View>
  );
});

export default function Org() {
  const { colors } = useTheme();
  const { data, isLoading, error, refetch, isRefetching } = useQuery({
    queryKey: ["tree"],
    queryFn: () => api<{ roots: Node[]; total: number }>("/org/tree"),
  });
  const [expanded, setExpanded] = useState<Set<string>>(new Set());
  const [initialised, setInitialised] = useState(false);

  // Expand the first two levels by default.
  if (data && !initialised) {
    const s = new Set<string>();
    data.roots.forEach((r) => {
      s.add(`/${r.id}`);
      r.children.forEach((c) => c.children.length && s.add(`/${r.id}/${c.id}`));
    });
    setExpanded(s);
    setInitialised(true);
  }

  const toggle = (key: string) =>
    setExpanded((prev) => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });

  const expandAll = () => {
    const all = new Set<string>();
    const walk = (nodes: Node[], path: string) =>
      nodes.forEach((n) => {
        const key = `${path}/${n.id}`;
        if (n.children.length) {
          all.add(key);
          walk(n.children.filter((c) => c.relation === "primary"), key);
        }
      });
    walk(data?.roots ?? [], "");
    setExpanded(all);
  };
  const allOpen = data ? expanded.size >= collectIds(data.roots, new Set()).size : false;

  return (
    <View style={{ flex: 1, backgroundColor: colors.surface }} testID="org-screen">
      <ScreenHeader
        title="Organization"
        testID="org-screen-header"
        back
        subtitle={data ? `${data.total} people in your view` : undefined}
        right={
          <Button
            label={allOpen ? "Collapse" : "Expand all"}
            compact
            variant="secondary"
            onPress={() => (allOpen ? setExpanded(new Set()) : expandAll())}
            testID="org-expand-all-button"
          />
        }
      />
      {isLoading ? (
        <View style={{ padding: space.lg, gap: space.sm }}>
          <Skeleton height={52} />
          <Skeleton height={52} style={{ marginLeft: 24 }} />
          <Skeleton height={52} style={{ marginLeft: 48 }} />
        </View>
      ) : error ? (
        <ErrorState message={(error as Error).message} onRetry={refetch} />
      ) : (
        <ScrollView
          contentContainerStyle={{ padding: space.lg, paddingBottom: space.xl }}
          refreshControl={<RefreshControl refreshing={isRefetching} onRefresh={() => { refetch(); }} tintColor={colors.brandPrimary} />}
          testID="org-tree"
        >
          {data?.roots.map((r) => <TreeNode key={r.id} node={r} depth={0} expanded={expanded} toggle={toggle} path="" />)}
        </ScrollView>
      )}
    </View>
  );
}
