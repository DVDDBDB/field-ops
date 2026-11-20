import { useRouter } from "expo-router";
import { useState } from "react";
import { Pressable, ScrollView, View } from "react-native";

import { api } from "@/src/api";
import { useAuth, useSession } from "@/src/auth";
import { setThemePreference, ThemePreference, useTheme, useThemePreference } from "@/src/theme";
import { Avatar, Badge, Banner, Button, Card, Icon, IconName, ListRow, radius, ScreenHeader, SectionTitle, space, T } from "@/src/ui";
import { useToast } from "@/src/toast";
import { useTracking } from "@/src/tracking/provider";
import { HomeBaseCard } from "@/src/plan/HomeBaseCard";

const MODES: { key: ThemePreference; label: string; icon: IconName }[] = [
  { key: "system", label: "System", icon: "smartphone" },
  { key: "light", label: "Light", icon: "sun" },
  { key: "dark", label: "Dark", icon: "moon" },
];

function PrivacySection() {
  const { company } = useSession();
  const { day, withdrawConsent } = useTracking();
  const router = useRouter();
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [error, setError] = useState<string | null>(null);
  return (
    <View testID="privacy-section">
      <SectionTitle>Privacy</SectionTitle>
      <Card style={{ gap: space.md }}>
        <ListRow
          icon="map-pin"
          label="Location sharing"
          value={day?.consent ? `Consent given ${new Date(day.consent.agreed_at).toLocaleDateString("en-IN", { timeZone: company.timezone })} (v${day.consent.version})` : "Not given"}
          testID="privacy-consent-status"
          last
        />
        {error ? <Banner message={error} /> : null}
        {day?.consent ? (
          <Button
            label={confirming ? "Tap again to confirm — tracking stops" : "Withdraw consent"}
            variant="danger"
            icon="x-circle"
            loading={busy}
            testID="withdraw-consent-button"
            onPress={async () => {
              if (!confirming) {
                setConfirming(true);
                return;
              }
              setConfirming(false);
              setBusy(true);
              setError(null);
              try {
                await withdrawConsent();
                toast("Consent withdrawn. Tracking stopped.");
              } catch (e) {
                setError(e instanceof Error ? e.message : "Something went wrong");
              } finally {
                setBusy(false);
              }
            }}
          />
        ) : (
          <Button label="Review location sharing" variant="outline" icon="shield" onPress={() => router.push("/consent")} testID="privacy-review-consent-button" />
        )}
      </Card>
    </View>
  );
}

export default function Profile() {
  const { user, company, capabilities } = useSession();
  const { logout } = useAuth();
  const router = useRouter();
  const { colors } = useTheme();
  const pref = useThemePreference();

  return (
    <View style={{ flex: 1, backgroundColor: colors.surface }} testID="profile-screen">
      <ScreenHeader title="Profile" />
      <ScrollView contentContainerStyle={{ padding: space.lg, gap: space.xl, paddingBottom: space.xl }}>
        <Card>
          <View style={{ flexDirection: "row", alignItems: "center", gap: space.md }}>
            <Avatar name={user.name} size={56} />
            <View style={{ flex: 1, minWidth: 0 }}>
              <T variant="heading" numberOfLines={1} testID="profile-name">
                {user.name}
              </T>
              <T variant="caption" color="muted" numberOfLines={1}>
                {user.email}
              </T>
              <View style={{ flexDirection: "row", gap: space.xs, marginTop: space.xs, flexWrap: "wrap" }}>
                <Badge label={user.role_label} tone="brand" testID="profile-role" />
                {company.is_demo ? <Badge label="Demo" tone="demo" /> : null}
              </View>
            </View>
          </View>
          <View style={{ height: 1, backgroundColor: colors.divider, marginVertical: space.md }} />
          <ListRow icon="home" label="Company" value={company.name} />
          <ListRow icon="hash" label="Employee code" value={user.employee_code} />
          <ListRow icon="phone" label="Phone" value={user.phone} />
          {user.manager ? <ListRow icon="user-check" label={user.role === "field_employee" ? "Primary supervisor" : "Reports to"} value={user.manager.name} /> : null}
          {user.additional_supervisors.length ? <ListRow icon="users" label="Additional supervisors" value={user.additional_supervisors.map((a) => a.name).join(", ")} /> : null}
          <ListRow icon="map-pin" label="Region" value={user.regions.map((r) => r.name).join(", ") || "No region"} last />
        </Card>

        {user.role === "field_employee" ? <HomeBaseCard /> : null}

        <Card style={{ gap: 0, paddingVertical: space.xs }}>
          <ListRow icon="bell" label="Notifications" value="Push & email by category" onPress={() => router.push("/notification-settings")} testID="profile-notification-settings" />
          <ListRow icon="file-text" label="Summaries" value="Daily & weekly reports" onPress={() => router.push("/summaries")} testID="profile-summaries" />
          <ListRow icon="message-circle" label="Ask AI" value="Questions about your team's data" onPress={() => router.push("/ask-ai")} testID="profile-ask-ai" />
          <ListRow icon="calendar" label="Leave" value="Balances and requests" onPress={() => router.push("/leave")} testID="profile-leave" />
          <ListRow icon="credit-card" label="Expenses" value="Travel allowance and claims" onPress={() => router.push("/expenses")} testID="profile-expenses" />
          {user.role !== "field_employee" ? <ListRow icon="inbox" label="Approvals" value="Plans, leave and expenses" onPress={() => router.push("/approvals")} testID="profile-approvals" /> : null}
          {user.role !== "field_employee" ? <ListRow icon="shuffle" label="Balance workload" value="Tomorrow's visits" onPress={() => router.push("/workload")} testID="profile-workload" /> : null}
          <ListRow icon="link" label="Connections" value="WhatsApp & Google Calendar" onPress={() => router.push("/connections")} testID="profile-connections" last />
        </Card>

        <View>
          <SectionTitle>Appearance</SectionTitle>
          <View style={{ flexDirection: "row", gap: space.sm }} testID="appearance-selector">
            {MODES.map((m) => {
              const on = pref === m.key;
              return (
                <Pressable
                  key={m.key}
                  testID={`appearance-${m.key}-button`}
                  onPress={() => {
                    setThemePreference(m.key);
                    api("/auth/me/preferences", { method: "PUT", body: { theme: m.key } }).catch(() => null);
                  }}
                  style={{
                    flex: 1,
                    minHeight: 64,
                    borderRadius: radius.md,
                    borderWidth: 1.5,
                    borderColor: on ? colors.brandPrimary : colors.border,
                    backgroundColor: on ? colors.brandTertiary : colors.surfaceSecondary,
                    alignItems: "center",
                    justifyContent: "center",
                    gap: space.xs,
                  }}
                >
                  <Icon name={m.icon} size={18} color={on ? "onBrandTertiary" : "onSurfaceTertiary"} />
                  <T variant="bodyStrong" color={on ? "onBrandTertiary" : "onSurfaceTertiary"}>
                    {m.label}
                  </T>
                </Pressable>
              );
            })}
          </View>
        </View>

        {user.role === "field_employee" ? <PrivacySection /> : null}

        <View>
          <SectionTitle>Account</SectionTitle>
          <Card style={{ paddingVertical: space.xs }}>
            <ListRow icon="lock" label="Change password" onPress={() => router.push("/change-password")} testID="profile-change-password-link" last={!capabilities.view_audit && !capabilities.edit_company && !capabilities.manage_permissions && !capabilities.manage_regions} />
            {capabilities.edit_company ? <ListRow icon="settings" label="Company settings" onPress={() => router.push("/company")} testID="profile-company-settings-link" /> : null}
            {capabilities.manage_regions ? <ListRow icon="map" label="Regions" onPress={() => router.push("/regions")} testID="profile-regions-link" /> : null}
            {capabilities.manage_permissions ? <ListRow icon="sliders" label="Permissions" onPress={() => router.push("/permissions")} testID="profile-permissions-link" /> : null}
            {capabilities.view_audit ? <ListRow icon="activity" label="Audit log" onPress={() => router.push("/audit")} testID="profile-audit-log-link" last /> : null}
          </Card>
        </View>

        <Button
          label="Log out"
          variant="danger"
          icon="log-out"
          testID="logout-button"
          onPress={async () => {
            await logout();
            router.replace("/login");
          }}
        />
        <T variant="caption" color="muted" style={{ textAlign: "center" }}>
          FieldPilot AI · {company.timezone} · {company.currency}
        </T>
      </ScrollView>
    </View>
  );
}
