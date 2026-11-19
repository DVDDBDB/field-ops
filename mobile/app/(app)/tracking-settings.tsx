import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Switch, View } from "react-native";
import { KeyboardAwareScrollView } from "react-native-keyboard-controller";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { api } from "@/src/api";
import { TimeField } from "@/src/pickers";
import { useTheme } from "@/src/theme";
import { useToast } from "@/src/toast";
import { Banner, Button, Chip, Input, ScreenHeader, SectionTitle, space, T } from "@/src/ui";

const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const NUM: [string, string, string][] = [
  ["interval_s", "Tracking interval (seconds)", "tracking-interval-input"],
  ["min_distance_m", "Minimum movement distance (metres)", "tracking-min-distance-input"],
  ["geofence_radius_m", "Geofence default radius (metres)", "tracking-geofence-radius-input"],
  ["inactivity_min", "Inactivity threshold (minutes)", "tracking-inactivity-input"],
  ["low_accuracy_m", "Low-accuracy threshold (metres)", "tracking-low-accuracy-input"],
];
const ADV: [string, string, string][] = [
  ["no_signal_extra_min", "No-signal grace (minutes, added to 3× interval)", "tracking-no-signal-input"],
  ["outside_work_area_min", "Outside work area after (minutes)", "tracking-outside-area-input"],
  ["poor_accuracy_min", "Poor accuracy after (minutes)", "tracking-poor-accuracy-input"],
  ["missed_visit_grace_min", "Missed-visit grace period (minutes after a meeting ends)", "tracking-missed-visit-grace-input"],
  ["follow_up_reminder_min", "Follow-up reminder lead time (minutes before due)", "tracking-follow-up-reminder-input"],
];

const P7: [string, string, string][] = [
  ["missed_checkin_min", "Missed check-in after (minutes past start)", "tracking-missed-checkin-input"],
  ["late_tolerance_min", "Late arrival tolerance (minutes)", "tracking-late-tolerance-input"],
  ["report_threshold_min", "Incomplete report after (minutes past departure)", "tracking-report-threshold-input"],
  ["escalation_employee_min", "Escalate to supervisor after (minutes open)", "tracking-escalation-employee-input"],
  ["escalation_supervisor_min", "Escalate to RM & Admins after (minutes)", "tracking-escalation-supervisor-input"],
  ["unproductive_min_visits", "Unproductive plan: fewer than (visits)", "tracking-unproductive-visits-input"],
  ["unproductive_idle_min", "Unproductive plan: idle gaps over (minutes)", "tracking-unproductive-idle-input"],
  ["daily_summary_offset_min", "Daily summaries after day end (minutes)", "tracking-daily-summary-offset-input"],
  ["briefing_offset_min", "AI briefing after day end (minutes)", "tracking-briefing-offset-input"],
];

type S = Record<string, any>;

export default function TrackingSettings() {
  const qc = useQueryClient();
  const toast = useToast();
  const insets = useSafeAreaInsets();
  const { colors } = useTheme();
  const q = useQuery({ queryKey: ["tracking-settings"], queryFn: () => api<S>("/tracking/settings") });
  const [form, setForm] = useState<S | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (q.data && !form) setForm({ ...q.data, ...Object.fromEntries([...NUM, ...ADV, ...P7].map(([k]) => [k, String(q.data[k])])) });
  }, [q.data, form]);

  const save = async () => {
    if (!form) return;
    setError(null);
    setBusy(true);
    try {
      const body: S = { working_days: form.working_days, start: form.start, end: form.end, auto_carry_forward: form.auto_carry_forward, plans_require_approval: form.plans_require_approval, weekly_summary_time: form.weekly_summary_time, email_summaries: form.email_summaries };
      [...NUM, ...ADV, ...P7].forEach(([k]) => (body[k] = Number(form[k])));
      const res = await api<S>("/tracking/settings", { method: "PUT", body });
      qc.setQueryData(["tracking-settings"], res);
      qc.invalidateQueries({ queryKey: ["live"] });
      toast("Tracking settings saved");
    } catch (e) {
      const msg = e instanceof Error ? e.message : "Something went wrong";
      setError(msg);
      toast(msg, "error");
    } finally {
      setBusy(false);
    }
  };

  const set = (k: string) => (v: string) => setForm((f) => ({ ...f!, [k]: v }));
  const d = q.data?.defaults;

  return (
    <View style={{ flex: 1, backgroundColor: colors.surface }} testID="tracking-settings-screen">
      <ScreenHeader title="Tracking settings" subtitle={q.data ? `Timezone ${q.data.timezone}` : undefined} back />
      {form ? (
        <KeyboardAwareScrollView bottomOffset={24} keyboardShouldPersistTaps="handled" contentContainerStyle={{ padding: space.lg, gap: space.lg, paddingBottom: insets.bottom + space.xl }}>
          {error ? <Banner message={error} testID="tracking-settings-error" /> : null}
          <SectionTitle>Working days</SectionTitle>
          <View style={{ flexDirection: "row", flexWrap: "wrap", gap: space.sm }}>
            {DAYS.map((day, i) => (
              <Chip
                key={day}
                label={day}
                selected={form.working_days.includes(i)}
                testID={`tracking-day-${day.toLowerCase()}`}
                onPress={() => setForm((f) => ({ ...f!, working_days: f!.working_days.includes(i) ? f!.working_days.filter((x: number) => x !== i) : [...f!.working_days, i].sort() }))}
              />
            ))}
          </View>
          <View style={{ flexDirection: "row", gap: space.sm }}>
            <View style={{ flex: 1 }}>
              <TimeField label="Start" testID="tracking-start-input" value={form.start} onChange={set("start")} />
            </View>
            <View style={{ flex: 1 }}>
              <TimeField label="End" testID="tracking-end-input" value={form.end} onChange={set("end")} />
            </View>
          </View>
          {NUM.map(([k, label, id]) => (
            <Input key={k} label={label} testID={id} value={form[k]} onChangeText={set(k)} keyboardType="number-pad" hint={d ? `Default ${d[k]}` : undefined} />
          ))}
          <SectionTitle>Day plans</SectionTitle>
          {([["auto_carry_forward", "Auto carry-forward", "Unfinished Flexible meetings move to the next working day"], ["plans_require_approval", "Plans require supervisor approval", "Employees submit day plans for approval"]] as const).map(([k, label, hint]) => (
            <View key={k} style={{ flexDirection: "row", alignItems: "center", gap: space.md, minHeight: 52 }}>
              <View style={{ flex: 1 }}>
                <T variant="bodyStrong">{label}</T>
                <T variant="caption" color="muted">{hint}</T>
              </View>
              <Switch value={!!form[k]} onValueChange={(v) => setForm({ ...form, [k]: v })} trackColor={{ true: colors.brandPrimary, false: colors.border }} testID={`tracking-${k.replace(/_/g, "-")}-switch`} />
            </View>
          ))}
          <SectionTitle>Alerts, escalation & summaries</SectionTitle>
          {P7.map(([k, label, id]) => (
            <Input key={k} label={label} testID={id} value={form[k]} onChangeText={set(k)} keyboardType="number-pad" hint={d ? `Default ${d[k]}` : undefined} />
          ))}
          <TimeField label="Weekly summary (Monday)" testID="tracking-weekly-summary-time-input" value={form.weekly_summary_time} onChange={set("weekly_summary_time")} />
          <View style={{ flexDirection: "row", alignItems: "center", gap: space.md, minHeight: 52 }}>
            <View style={{ flex: 1 }}>
              <T variant="bodyStrong">Email summaries</T>
              <T variant="caption" color="muted">Send daily, team and weekly summaries by email too</T>
            </View>
            <Switch value={!!form.email_summaries} onValueChange={(v) => setForm({ ...form, email_summaries: v })} trackColor={{ true: colors.brandPrimary, false: colors.border }} testID="tracking-email-summaries-switch" />
          </View>
          <SectionTitle>Advanced</SectionTitle>
          {ADV.map(([k, label, id]) => (
            <Input key={k} label={label} testID={id} value={form[k]} onChangeText={set(k)} keyboardType="number-pad" hint={d ? `Default ${d[k]}` : undefined} />
          ))}
          <T variant="caption" color="muted">
            Defaults: Mon–Sat 09:00–19:00, 60 s, 25 m, 150 m, 30 min, 100 m.
          </T>
          <Button label="Save settings" testID="tracking-settings-save-button" loading={busy} onPress={save} />
        </KeyboardAwareScrollView>
      ) : null}
    </View>
  );
}
