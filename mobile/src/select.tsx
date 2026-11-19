import { useState } from "react";
import { Pressable, ScrollView, View } from "react-native";

import { useTheme } from "@/src/theme";
import { Button, Icon, radius, Sheet, space, T } from "@/src/ui";

export type Option = { value: string; label: string; sub?: string };

/** Form field that opens a bottom sheet to pick one or many options. */
export function SelectField({
  label,
  placeholder,
  options,
  value,
  onChange,
  multiple,
  error,
  testID,
  disabled,
  hint,
}: {
  label: string;
  placeholder: string;
  options: Option[];
  value: string[];
  onChange: (v: string[]) => void;
  multiple?: boolean;
  error?: string | null;
  testID: string;
  disabled?: boolean;
  hint?: string;
}) {
  const { colors } = useTheme();
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState<string[]>(value);
  const selected = options.filter((o) => value.includes(o.value));
  const text = selected.length ? selected.map((o) => o.label).join(", ") : placeholder;

  const toggle = (v: string) => {
    if (!multiple) {
      onChange([v]);
      setOpen(false);
      return;
    }
    setDraft((d) => (d.includes(v) ? d.filter((x) => x !== v) : [...d, v]));
  };

  return (
    <View style={{ gap: space.xs + 2 }}>
      <T variant="label" color="onSurfaceTertiary">
        {label}
      </T>
      <Pressable
        testID={testID}
        disabled={disabled}
        onPress={() => {
          setDraft(value);
          setOpen(true);
        }}
        style={{
          minHeight: 50,
          borderRadius: radius.md,
          borderWidth: 1,
          borderColor: error ? colors.error : colors.border,
          backgroundColor: disabled ? colors.surfaceTertiary : colors.surfaceSecondary,
          paddingHorizontal: space.md,
          paddingVertical: space.sm,
          flexDirection: "row",
          alignItems: "center",
          gap: space.sm,
        }}
      >
        <T variant={selected.length ? "bodyStrong" : "body"} color={selected.length ? "onSurface" : "muted"} style={{ flex: 1 }} numberOfLines={2}>
          {text}
        </T>
        {!disabled ? <Icon name="chevron-down" size={18} color="muted" /> : null}
      </Pressable>
      {error ? (
        <T variant="caption" color="error" testID={`${testID}-error`}>
          {error}
        </T>
      ) : hint ? (
        <T variant="caption" color="muted">
          {hint}
        </T>
      ) : null}
      <Sheet visible={open} onClose={() => setOpen(false)} title={label} testID={`${testID}-sheet`}>
        <ScrollView style={{ maxHeight: 420 }} contentContainerStyle={{ gap: space.xs }}>
          {options.length === 0 ? (
            <T color="muted" style={{ paddingVertical: space.lg }}>
              No options available.
            </T>
          ) : null}
          {options.map((o) => {
            const isOn = multiple ? draft.includes(o.value) : value.includes(o.value);
            return (
              <Pressable
                key={o.value}
                testID={`${testID}-option-${o.value}`}
                onPress={() => toggle(o.value)}
                style={({ pressed }) => ({
                  flexDirection: "row",
                  alignItems: "center",
                  gap: space.md,
                  minHeight: 52,
                  paddingHorizontal: space.md,
                  borderRadius: radius.md,
                  backgroundColor: isOn ? colors.brandTertiary : pressed ? colors.surfaceTertiary : "transparent",
                })}
              >
                <View style={{ flex: 1, minWidth: 0 }}>
                  <T variant="bodyStrong" numberOfLines={1}>
                    {o.label}
                  </T>
                  {o.sub ? (
                    <T variant="caption" color="muted" numberOfLines={1}>
                      {o.sub}
                    </T>
                  ) : null}
                </View>
                <Icon name={isOn ? (multiple ? "check-square" : "check-circle") : multiple ? "square" : "circle"} size={20} color={isOn ? "brandPrimary" : "muted"} />
              </Pressable>
            );
          })}
        </ScrollView>
        {multiple ? (
          <Button
            label="Done"
            testID={`${testID}-done-button`}
            style={{ marginTop: space.lg }}
            onPress={() => {
              onChange(draft);
              setOpen(false);
            }}
          />
        ) : null}
      </Sheet>
    </View>
  );
}
