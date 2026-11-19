// Date / time pickers: native pickers on iOS & Android, a calendar + time-slot sheet on web.
// Values are company-local strings: dates "YYYY-MM-DD", times "HH:MM".
import DateTimePicker, { DateTimePickerAndroid } from "@react-native-community/datetimepicker";
import { useQuery } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState } from "react";
import { Platform, Pressable, ScrollView, View } from "react-native";

import { api } from "@/src/api";
import { useTheme } from "@/src/theme";
import { Button, Icon, radius, Sheet, space, T } from "@/src/ui";
import { addDays, dayLabel } from "@/src/visits/types";

const pad = (n: number) => String(n).padStart(2, "0");
const toDate = (d: string, t = "12:00") => {
  const [y, m, day] = (d || "2000-01-01").split("-").map(Number);
  const [h, min] = (t || "12:00").split(":").map(Number);
  return new Date(y, m - 1, day, h, min);
};
const dateStr = (d: Date) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
const timeStr = (d: Date) => `${pad(d.getHours())}:${pad(d.getMinutes())}`;

/** Company "now": today's date and the next round half-hour, in the company timezone. */
export function useCompanyNow() {
  const q = useQuery({ queryKey: ["meetings-today"], queryFn: () => api<{ today: string; timezone: string }>(`/meetings?status=none`) });
  return useMemo(() => {
    if (!q.data) return { today: "", nextSlot: "", slotDate: "", minTimeFor: (_d: string) => undefined as string | undefined };
    const parts = new Intl.DateTimeFormat("en-GB", { timeZone: q.data.timezone, hour: "2-digit", minute: "2-digit", hour12: false }).formatToParts(new Date());
    const h = Number(parts.find((p) => p.type === "hour")?.value ?? 0) % 24;
    const m = Number(parts.find((p) => p.type === "minute")?.value ?? 0);
    const raw = Math.ceil((h * 60 + m + 1) / 30) * 30;
    const overflow = raw >= 24 * 60; // past 23:30 -> next slot is tomorrow 00:00
    const mins = overflow ? 0 : raw;
    const today = q.data.today;
    const nextSlot = `${pad(Math.floor(mins / 60))}:${pad(mins % 60)}`;
    const slotDate = overflow ? addDays(today, 1) : today;
    /** Earliest selectable time for a date (only today is limited). */
    const minTimeFor = (d: string) => (d !== today ? undefined : overflow ? "24:00" : nextSlot);
    return { today, nextSlot, slotDate, minTimeFor };
  }, [q.data]);
}

function Field({ label, text, icon, onPress, testID, placeholder }: { label: string; text: string; icon: "calendar" | "clock"; onPress: () => void; testID?: string; placeholder: string }) {
  const { colors } = useTheme();
  return (
    <View style={{ gap: space.xs + 2 }}>
      <T variant="label" color="onSurfaceTertiary">
        {label}
      </T>
      <Pressable
        onPress={onPress}
        testID={testID}
        accessibilityRole="button"
        accessibilityLabel={`${label}: ${text || placeholder}`}
        style={({ pressed }) => ({ minHeight: 50, borderRadius: radius.md, borderWidth: 1, borderColor: pressed ? colors.brandPrimary : colors.border, backgroundColor: colors.surfaceSecondary, flexDirection: "row", alignItems: "center", gap: space.sm, paddingHorizontal: space.md })}
      >
        <Icon name={icon} size={18} color="brandPrimary" />
        <T variant="bodyStrong" color={text ? "onSurface" : "muted"} style={{ flex: 1 }} numberOfLines={1} testID={testID ? `${testID}-value` : undefined}>
          {text || placeholder}
        </T>
        <Icon name="chevron-down" size={16} color="muted" />
      </Pressable>
    </View>
  );
}

function MonthGrid({ value, onPick, minDate }: { value: string; onPick: (d: string) => void; minDate?: string }) {
  const { colors } = useTheme();
  const [month, setMonth] = useState(() => (value || dateStr(new Date())).slice(0, 7));
  const [y, m] = month.split("-").map(Number);
  const first = new Date(y, m - 1, 1);
  const lead = (first.getDay() + 6) % 7; // Monday first
  const days = new Date(y, m, 0).getDate();
  const cells = [...Array(lead).fill(null), ...Array.from({ length: days }, (_, i) => `${month}-${pad(i + 1)}`)];
  const shift = (n: number) => {
    const d = new Date(y, m - 1 + n, 1);
    setMonth(`${d.getFullYear()}-${pad(d.getMonth() + 1)}`);
  };
  return (
    <View style={{ gap: space.sm }} testID="date-picker-grid">
      <View style={{ flexDirection: "row", alignItems: "center" }}>
        <Pressable onPress={() => shift(-1)} hitSlop={8} style={{ padding: space.sm }} testID="date-picker-prev-month">
          <Icon name="chevron-left" size={20} color="onSurface" />
        </Pressable>
        <T variant="heading" style={{ flex: 1, textAlign: "center" }} testID="date-picker-month">
          {first.toLocaleDateString("en-IN", { month: "long", year: "numeric" })}
        </T>
        <Pressable onPress={() => shift(1)} hitSlop={8} style={{ padding: space.sm }} testID="date-picker-next-month">
          <Icon name="chevron-right" size={20} color="onSurface" />
        </Pressable>
      </View>
      <View style={{ flexDirection: "row" }}>
        {["M", "T", "W", "T", "F", "S", "S"].map((d, i) => (
          <T key={i} variant="label" color="muted" style={{ flex: 1, textAlign: "center" }}>
            {d}
          </T>
        ))}
      </View>
      <View style={{ flexDirection: "row", flexWrap: "wrap" }}>
        {cells.map((d, i) => {
          const disabled = !d || (!!minDate && d < minDate);
          const sel = d === value;
          return (
            <View key={i} style={{ width: `${100 / 7}%`, aspectRatio: 1, padding: 2 }}>
              {d ? (
                <Pressable
                  disabled={disabled}
                  onPress={() => onPick(d)}
                  testID={`date-picker-day-${d}`}
                  style={({ pressed }) => ({ flex: 1, borderRadius: radius.pill, alignItems: "center", justifyContent: "center", backgroundColor: sel ? colors.brandPrimary : pressed ? colors.surfaceTertiary : "transparent" })}
                >
                  <T variant="bodyStrong" color={sel ? "onBrandPrimary" : disabled ? "muted" : "onSurface"} style={disabled ? { opacity: 0.4 } : undefined}>
                    {Number(d.slice(8))}
                  </T>
                </Pressable>
              ) : null}
            </View>
          );
        })}
      </View>
    </View>
  );
}

export function DateField({ label, value, onChange, testID, minDate, placeholder = "Choose a date" }: { label: string; value: string; onChange: (d: string) => void; testID?: string; minDate?: string; placeholder?: string }) {
  const { scheme } = useTheme();
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState(value);
  const now = useCompanyNow();
  const show = () => {
    if (Platform.OS === "android") {
      DateTimePickerAndroid.open({
        value: toDate(value || now.today || dateStr(new Date())),
        mode: "date",
        minimumDate: minDate ? toDate(minDate) : undefined,
        onChange: (e, d) => e.type === "set" && d && onChange(dateStr(d)),
      });
    } else {
      setDraft(value || now.today);
      setOpen(true);
    }
  };
  const text = value ? dayLabel(value, now.today || undefined) : "";
  return (
    <>
      <Field label={label} text={text} icon="calendar" onPress={show} testID={testID} placeholder={placeholder} />
      <Sheet visible={open} onClose={() => setOpen(false)} title={label} testID={testID ? `${testID}-sheet` : undefined}>
        <View style={{ gap: space.md }}>
          {Platform.OS === "ios" ? (
            <DateTimePicker value={toDate(draft || dateStr(new Date()))} mode="date" display="inline" themeVariant={scheme} minimumDate={minDate ? toDate(minDate) : undefined} onChange={(_, d) => d && setDraft(dateStr(d))} />
          ) : (
            <MonthGrid value={draft} minDate={minDate} onPick={(d) => { onChange(d); setOpen(false); }} />
          )}
          {Platform.OS === "ios" ? <Button label="Done" onPress={() => { onChange(draft); setOpen(false); }} testID={testID ? `${testID}-done` : undefined} /> : null}
          {now.today && Platform.OS !== "ios" ? (
            <View style={{ flexDirection: "row", gap: space.sm }}>
              <Button label="Today" compact variant="outline" onPress={() => { onChange(now.today); setOpen(false); }} testID={testID ? `${testID}-today` : undefined} style={{ flex: 1 }} />
              <Button label="Tomorrow" compact variant="outline" onPress={() => { onChange(addDays(now.today, 1)); setOpen(false); }} testID={testID ? `${testID}-tomorrow` : undefined} style={{ flex: 1 }} />
            </View>
          ) : null}
        </View>
      </Sheet>
    </>
  );
}

const SLOTS = Array.from({ length: 96 }, (_, i) => `${pad(Math.floor(i / 4))}:${pad((i % 4) * 15)}`);

export function TimeField({ label, value, onChange, testID, minTime, placeholder = "Choose a time" }: { label: string; value: string; onChange: (t: string) => void; testID?: string; minTime?: string; placeholder?: string }) {
  const { colors, scheme } = useTheme();
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState(value);
  const now = useCompanyNow();
  const show = () => {
    if (Platform.OS === "android") {
      DateTimePickerAndroid.open({
        value: toDate("2000-01-01", value || now.nextSlot || "09:00"),
        mode: "time",
        is24Hour: true,
        onChange: (e, d) => e.type === "set" && d && onChange(timeStr(d)),
      });
    } else {
      setDraft(value || now.nextSlot);
      setOpen(true);
    }
  };
  const slots = value && !SLOTS.includes(value) ? [...SLOTS, value].sort() : SLOTS;
  const target = value || (minTime && minTime < "24:00" ? minTime : now.nextSlot) || "09:00";
  const startIdx = Math.max(0, slots.findIndex((t) => t >= target));
  const scroller = useRef<any>(null);
  useEffect(() => {
    if (!open || Platform.OS === "ios") return;
    const y = Math.max(0, Math.floor(startIdx / 4) * 52 - 52);
    const timers = [60, 250].map((ms) => setTimeout(() => scroller.current?.scrollTo({ y, animated: false }), ms));
    return () => timers.forEach(clearTimeout);
  }, [open, startIdx]);
  return (
    <>
      <Field label={label} text={value} icon="clock" onPress={show} testID={testID} placeholder={placeholder} />
      <Sheet visible={open} onClose={() => setOpen(false)} title={label} testID={testID ? `${testID}-sheet` : undefined}>
        {Platform.OS === "ios" ? (
          <View style={{ gap: space.md }}>
            <DateTimePicker value={toDate("2000-01-01", draft || "09:00")} mode="time" display="spinner" minuteInterval={5} themeVariant={scheme} locale="en_GB" onChange={(_, d) => d && setDraft(timeStr(d))} />
            <Button label="Done" onPress={() => { onChange(draft); setOpen(false); }} testID={testID ? `${testID}-done` : undefined} />
          </View>
        ) : (
          <ScrollView ref={scroller} style={{ maxHeight: 340 }} testID="time-picker-slots">
            <View style={{ flexDirection: "row", flexWrap: "wrap" }}>
              {slots.map((t) => (
                <View key={t} style={{ width: "25%", height: 52, padding: 4, opacity: minTime && t < minTime ? 0.35 : 1 }}>
                  <Pressable
                    disabled={!!minTime && t < minTime}
                    onPress={() => { onChange(t); setOpen(false); }}
                    testID={`time-picker-slot-${t.replace(":", "")}`}
                    style={({ pressed }) => ({ flex: 1, borderRadius: radius.md, alignItems: "center", justifyContent: "center", borderWidth: 1, borderColor: t === value ? colors.brandPrimary : colors.border, backgroundColor: t === value ? colors.brandPrimary : pressed ? colors.surfaceTertiary : colors.surfaceSecondary })}
                  >
                    <T variant="bodyStrong" color={t === value ? "onBrandPrimary" : "onSurface"}>
                      {t}
                    </T>
                  </Pressable>
                </View>
              ))}
            </View>
          </ScrollView>
        )}
      </Sheet>
    </>
  );
}
