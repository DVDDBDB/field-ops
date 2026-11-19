import { useQuery } from "@tanstack/react-query";
import { useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { ActivityIndicator, FlatList, Modal, Pressable, TextInput, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { api, Person } from "@/src/api";
import { makeStyles, useTheme } from "@/src/theme";
import { Avatar, Badge, EmptyState, fonts, Icon, radius, space, T } from "@/src/ui";

export function personSubtitle(p: Person): string {
  return [p.role_label, p.employee_code, p.regions.map((r) => r.name).join(", ")].filter(Boolean).join(" · ");
}

export function PersonRow({ person, onPress, testID }: { person: Person; onPress: () => void; testID?: string }) {
  const s = useRowStyles();
  return (
    <Pressable testID={testID ?? `person-row-${person.id}`} onPress={onPress} style={({ pressed }) => [s.row, pressed && s.pressed]}>
      <Avatar name={person.name} />
      <View style={s.body}>
        <T variant="bodyStrong" numberOfLines={1}>
          {person.name}
        </T>
        <T variant="caption" color="muted" numberOfLines={1}>
          {personSubtitle(person)}
        </T>
        {(person.relation === "additional" || person.status !== "active" || person.is_demo) && (
          <View style={s.badges}>
            {person.relation === "additional" ? <Badge label="Additional" tone="brand" /> : null}
            {person.status !== "active" ? <Badge label="Inactive" tone="error" /> : null}
            {person.is_demo ? <Badge label="Demo" tone="demo" /> : null}
          </View>
        )}
      </View>
      <Icon name="chevron-right" size={18} color="muted" />
    </Pressable>
  );
}

const useRowStyles = makeStyles((c) => ({
  row: {
    flexDirection: "row",
    alignItems: "center",
    gap: space.md,
    paddingVertical: space.md,
    paddingHorizontal: space.lg,
    backgroundColor: c.surfaceSecondary,
    borderRadius: radius.md,
    borderWidth: 1,
    borderColor: c.border,
  },
  pressed: { opacity: 0.75, transform: [{ scale: 0.99 }] },
  body: { flex: 1, minWidth: 0, gap: 2 },
  badges: { flexDirection: "row", gap: space.xs, marginTop: space.xs, flexWrap: "wrap" },
}));

export function SearchBox({
  value,
  onChangeText,
  placeholder,
  testID,
  autoFocus,
}: {
  value: string;
  onChangeText: (t: string) => void;
  placeholder: string;
  testID?: string;
  autoFocus?: boolean;
}) {
  const { colors } = useTheme();
  return (
    <View
      style={{
        flexDirection: "row",
        alignItems: "center",
        gap: space.sm,
        height: 46,
        borderRadius: radius.md,
        backgroundColor: colors.surfaceTertiary,
        paddingHorizontal: space.md,
      }}
    >
      <Icon name="search" size={18} color="muted" />
      <TextInput
        testID={testID}
        value={value}
        onChangeText={onChangeText}
        placeholder={placeholder}
        placeholderTextColor={colors.muted}
        autoFocus={autoFocus}
        autoCapitalize="none"
        autoCorrect={false}
        style={{ flex: 1, fontFamily: fonts.medium, fontSize: 15, color: colors.onSurface, height: 44, outlineWidth: 0 } as any}
      />
      {value ? (
        <Pressable onPress={() => onChangeText("")} hitSlop={8} testID={testID ? `${testID}-clear` : undefined}>
          <Icon name="x-circle" size={18} color="muted" />
        </Pressable>
      ) : null}
    </View>
  );
}

function useDebounced<T>(value: T, ms = 250): T {
  const [v, setV] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setV(value), ms);
    return () => clearTimeout(t);
  }, [value, ms]);
  return v;
}

/** Team switcher: search people in your scope and open a profile in one tap. */
export function TeamSwitcher({ visible, onClose }: { visible: boolean; onClose: () => void }) {
  const insets = useSafeAreaInsets();
  const router = useRouter();
  const { colors } = useTheme();
  const [q, setQ] = useState("");
  const dq = useDebounced(q.trim());
  const { data, isFetching } = useQuery({
    queryKey: ["users", "switcher", dq],
    queryFn: () => api<{ items: Person[] }>(`/users?status=active&limit=50${dq ? `&q=${encodeURIComponent(dq)}` : ""}`),
    enabled: visible,
  });

  const open = (id: string) => {
    onClose();
    setQ("");
    router.push(`/person/${id}`);
  };

  return (
    <Modal visible={visible} animationType="slide" onRequestClose={onClose} presentationStyle="fullScreen">
      <View style={{ flex: 1, backgroundColor: colors.surface, paddingTop: insets.top + space.sm }} testID="team-switcher">
        <View style={{ flexDirection: "row", alignItems: "center", gap: space.md, paddingHorizontal: space.lg, paddingBottom: space.md }}>
          <View style={{ flex: 1 }}>
            <SearchBox value={q} onChangeText={setQ} placeholder="Search your team by name or code" testID="team-switcher-search-input" autoFocus />
          </View>
          <Pressable onPress={onClose} testID="team-switcher-close-button" hitSlop={8} style={{ minHeight: 44, justifyContent: "center" }}>
            <T variant="bodyStrong" color="brandPrimary">
              Close
            </T>
          </Pressable>
        </View>
        {isFetching && !data ? <ActivityIndicator style={{ marginTop: space.xl }} color={colors.brandPrimary} /> : null}
        <FlatList
          data={data?.items ?? []}
          keyExtractor={(p) => p.id}
          keyboardShouldPersistTaps="handled"
          contentContainerStyle={{ paddingHorizontal: space.lg, paddingBottom: insets.bottom + space.lg, gap: space.sm }}
          renderItem={({ item }) => <PersonRow person={item} onPress={() => open(item.id)} testID={`team-switcher-result-${item.id}`} />}
          ListEmptyComponent={
            data ? <EmptyState icon="users" title="No one found" body="Only people in your team appear here." testID="team-switcher-empty" /> : undefined
          }
        />
      </View>
    </Modal>
  );
}
