import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { View } from "react-native";
import { KeyboardAwareScrollView } from "react-native-keyboard-controller";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { api } from "@/src/api";
import { useSession } from "@/src/auth";
import { useTheme } from "@/src/theme";
import { useToast } from "@/src/toast";
import { Banner, Button, Card, Input, NoAccess, ScreenHeader, space, T } from "@/src/ui";

export default function Categories() {
  const { user } = useSession();
  const qc = useQueryClient();
  const toast = useToast();
  const insets = useSafeAreaInsets();
  const { colors } = useTheme();
  const q = useQuery({ queryKey: ["categories"], queryFn: () => api<{ items: string[]; defaults: string[] }>("/customer-categories") });
  const [name, setName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  if (user.role !== "super_admin" && user.role !== "admin") return <NoAccess title="Categories" />;

  const run = async (fn: () => Promise<{ items: string[] }>, msg: string) => {
    setError(null);
    setBusy(true);
    try {
      const res = await fn();
      qc.setQueryData(["categories"], { ...q.data, items: res.items });
      qc.invalidateQueries({ queryKey: ["customers-meta"] });
      toast(msg);
      setName("");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  };

  return (
    <View style={{ flex: 1, backgroundColor: colors.surface }} testID="categories-screen">
      <ScreenHeader title="Customer categories" back />
      <KeyboardAwareScrollView bottomOffset={24} keyboardShouldPersistTaps="handled" contentContainerStyle={{ padding: space.lg, gap: space.lg, paddingBottom: insets.bottom + space.xl }}>
        {error ? <Banner message={error} testID="categories-error" /> : null}
        <Card style={{ gap: 0, paddingVertical: space.sm }} testID="categories-list">
          {(q.data?.items ?? []).map((c, i) => (
            <View key={c} style={{ flexDirection: "row", alignItems: "center", minHeight: 52, borderTopWidth: i ? 1 : 0, borderTopColor: colors.divider }} testID={`category-row-${c.toLowerCase()}`}>
              <T variant="bodyStrong" style={{ flex: 1 }}>
                {c}
              </T>
              <Button label="Remove" compact variant="ghost" onPress={() => run(() => api(`/customer-categories/${encodeURIComponent(c)}`, { method: "DELETE" }), "Category removed")} testID={`category-remove-${c.toLowerCase()}`} />
            </View>
          ))}
        </Card>
        <Input label="New category" value={name} onChangeText={setName} placeholder="e.g. Education" testID="category-name-input" />
        <Button label="Add category" icon="plus" loading={busy} disabled={!name.trim()} onPress={() => run(() => api("/customer-categories", { method: "POST", body: { name } }), "Category added")} testID="category-add-button" />
        <T variant="caption" color="muted">Defaults: {(q.data?.defaults ?? []).join(", ")}. Categories in use can&apos;t be removed.</T>
      </KeyboardAwareScrollView>
    </View>
  );
}
