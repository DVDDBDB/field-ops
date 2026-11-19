import { useRouter } from "expo-router";
import { useState } from "react";
import { ScrollView, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { useSession } from "@/src/auth";
import { useTheme } from "@/src/theme";
import { promptSeenKey, useTracking } from "@/src/tracking/provider";
import { useToast } from "@/src/toast";
import { storage } from "@/src/utils/storage";
import { Banner, Button, Card, Icon, IconName, ScreenHeader, space, T } from "@/src/ui";

const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];


function Item({ icon, title, body }: { icon: IconName; title: string; body: string }) {
  return (
    <View style={{ flexDirection: "row", gap: space.md }}>
      <Icon name={icon} size={20} color="brandPrimary" />
      <View style={{ flex: 1 }}>
        <T variant="bodyStrong">{title}</T>
        <T color="muted">{body}</T>
      </View>
    </View>
  );
}

/** Location disclosure (REQ-57). Shown before the first check-in. */
export default function Consent() {
  const { user, company } = useSession();
  const { day, giveConsent } = useTracking();
  const router = useRouter();
  const toast = useToast();
  const insets = useSafeAreaInsets();
  const { colors } = useTheme();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const s = day?.settings;
  const hours = s ? `${s.working_days.map((d) => DAYS[d]).join(", ")} · ${s.start}–${s.end}` : "your company's working hours";

  const close = async (agreed: boolean) => {
    await storage.setItem(promptSeenKey(user.id), "1");
    if (!agreed) {
      router.back();
      return;
    }
    setBusy(true);
    try {
      await giveConsent();
      toast("Thanks — you can check in now");
      router.back();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  };

  return (
    <View style={{ flex: 1, backgroundColor: colors.surface }} testID="consent-screen">
      <ScreenHeader title="Location sharing" subtitle="Please read before your first check-in" back />
      <ScrollView contentContainerStyle={{ padding: space.lg, gap: space.lg, paddingBottom: insets.bottom + space.xl }}>
        <Card style={{ gap: space.lg }} testID="consent-disclosure">
          <Item icon="map-pin" title="What we collect" body="Your GPS position, its accuracy, speed, battery level and whether the device reports a simulated (mock) location." />
          <Item icon="clock" title="When" body={`Only between your day check-in and check-out, and only inside working hours (${hours}). Never outside them.`} />
          <Item icon="users" title="Who can see it" body="Your supervisors, your regional manager and your company admins. Nobody outside your company." />
          <Item icon="archive" title="How long it is kept" body={`Location points are kept for ${company.location_retention_days ?? 180} days, then deleted automatically. Attendance times stay with your work record.`} />
          <Item icon="toggle-left" title="Your choice" body="You can withdraw consent anytime in Profile → Privacy. Tracking stops immediately." />
        </Card>
        {error ? <Banner message={error} /> : null}
        <Button label="I agree" testID="consent-agree-button" loading={busy} onPress={() => close(true)} />
        <Button label="Not now" variant="ghost" testID="consent-not-now-button" onPress={() => close(false)} />
      </ScrollView>
    </View>
  );
}
