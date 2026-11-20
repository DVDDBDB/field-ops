import { useQuery } from "@tanstack/react-query";
import { useRouter } from "expo-router";
import { ReactNode, useState } from "react";
import { Pressable, RefreshControl, ScrollView, View } from "react-native";
import Animated, { FadeInDown } from "react-native-reanimated";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { api, Company, Person, RegionStat, Role, ROLE_LABELS } from "@/src/api";
import { useAuth, useSession } from "@/src/auth";
import { PersonRow, SearchBox, TeamSwitcher } from "@/src/people";
import { NotificationBell } from "@/src/notifications";
import { NeedsAttention, PerformanceCard } from "@/src/phase7/cards";
import { BreakCard } from "@/src/phase8/BreakCard";
import { PushPrompt } from "@/src/push";
import { makeStyles, useTheme } from "@/src/theme";
import { TodayCard } from "@/src/tracking/TodayCard";
import { TodayMeetings } from "@/src/visits/TodayMeetings";
import {
  Avatar,
  Badge,
  Button,
  Card,
  EmptyState,
  ErrorState,
  Icon,
  IconButton,
  IconName,
  ListRow,
  radius,
  SectionTitle,
  Skeleton,
  space,
  T,
} from "@/src/ui";

type Dash = {
  kind: "employee" | "supervisor" | "regional_manager" | "admin" | "super_admin";
  company: Company;
  profile?: Person;
  primary_supervisor?: Person["manager"];
  additional_supervisors?: Person["additional_supervisors"];
  today?: { items: unknown[]; empty_message: string };
  team_count?: number;
  team?: Person[];
  regions?: RegionStat[];
  supervisor_count?: number;
  employee_count?: number;
  role_counts?: Record<Role, number>;
  total_users?: number;
  inactive_users?: number;
  unassigned?: { supervisor_count: number; employee_count: number };
  has_team?: boolean;
};

function useDashboard() {
  return useQuery({ queryKey: ["dashboard"], queryFn: () => api<Dash>("/dashboard") });
}

function HomeHeader({ onSwitch }: { onSwitch?: () => void }) {
  const { user, company } = useSession();
  const insets = useSafeAreaInsets();
  const s = useStyles();
  let hour = new Date().getHours();
  try {
    hour = Number(new Intl.DateTimeFormat("en-GB", { hour: "numeric", hourCycle: "h23", timeZone: company.timezone }).format(new Date()));
  } catch {
    // device time fallback
  }
  const greet = hour < 12 ? "Good morning" : hour < 17 ? "Good afternoon" : "Good evening";
  return (
    <View style={[s.header, { paddingTop: insets.top + space.sm }]}>
      <View style={s.headerRow}>
        <View style={{ flex: 1, minWidth: 0 }}>
          <T variant="caption" color="muted">
            {greet}
          </T>
          <T variant="title" numberOfLines={1} testID="home-user-name">
            {user.name}
          </T>
          <View style={s.metaRow}>
            <Badge label={user.role_label} tone="brand" testID="home-user-role" />
            <T variant="caption" color="muted" numberOfLines={1} style={{ flexShrink: 1 }} testID="home-company-name">
              {company.name}
            </T>
            {company.is_demo ? <Badge label="Demo" tone="demo" testID="home-demo-badge" /> : null}
          </View>
        </View>
        <View style={{ flexDirection: "row", gap: space.sm }}>
          {onSwitch ? <IconButton icon="search" onPress={onSwitch} testID="team-switcher-button" label="Find a team member" /> : null}
          <NotificationBell />
        </View>
      </View>
    </View>
  );
}

function Body({ children, onRefresh, refreshing }: { children: ReactNode; onRefresh: () => void; refreshing: boolean }) {
  const { colors } = useTheme();
  return (
    <ScrollView
      contentContainerStyle={{ padding: space.lg, gap: space.xl, paddingBottom: space.xl + 72 }}
      refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={colors.brandPrimary} />}
    >
      {children}
    </ScrollView>
  );
}

function Metric({ label, value, icon, testID }: { label: string; value: number | string; icon: IconName; testID: string }) {
  const s = useStyles();
  return (
    <View style={s.metric} testID={testID}>
      <View style={s.metricIcon}>
        <Icon name={icon} size={16} color="onBrandTertiary" />
      </View>
      <T variant="metric" testID={`${testID}-value`}>
        {value}
      </T>
      <T variant="caption" color="muted" numberOfLines={2}>
        {label}
      </T>
    </View>
  );
}

function Shortcut({ icon, label, onPress, testID }: { icon: IconName; label: string; onPress: () => void; testID: string }) {
  const s = useStyles();
  return (
    <Animated.View entering={FadeInDown.duration(300)} style={s.shortcutWrap}>
      <Pressable testID={testID} onPress={onPress} style={({ pressed }) => [s.shortcut, pressed && { opacity: 0.7, transform: [{ scale: 0.98 }] }]}>
        <View style={s.metricIcon}>
          <Icon name={icon} size={16} color="onBrandTertiary" />
        </View>
        <T variant="bodyStrong" numberOfLines={1} style={{ flex: 1 }}>
          {label}
        </T>
      </Pressable>
    </Animated.View>
  );
}

function Loading() {
  return (
    <View style={{ padding: space.lg, gap: space.md }} testID="home-loading">
      <Skeleton height={120} />
      <Skeleton height={64} />
      <Skeleton height={64} />
    </View>
  );
}

// ---------------- Field employee ----------------
function EmployeeHome({ d }: { d: Dash }) {
  const s = useStyles();
  const router = useRouter();
  const p = d.profile!;
  return (
    <>
      <PushPrompt />
      <TodayCard />
      <BreakCard />
      <View style={{ flexDirection: "row", flexWrap: "wrap", gap: space.sm }}>
        <Shortcut icon="calendar" label="Leave" onPress={() => router.push("/leave")} testID="shortcut-leave" />
        <Shortcut icon="credit-card" label="Expenses" onPress={() => router.push("/expenses")} testID="shortcut-expenses" />
      </View>
      <PerformanceCard />
      <TodayMeetings emptyMessage={d.today?.empty_message ?? "Your visits will appear here"} />
      <Animated.View entering={FadeInDown.duration(300)}>
        <Card testID="employee-profile-card">
          <View style={{ flexDirection: "row", gap: space.md, alignItems: "center" }}>
            <Avatar name={p.name} size={56} />
            <View style={{ flex: 1, minWidth: 0 }}>
              <T variant="heading" numberOfLines={1}>
                {p.name}
              </T>
              <T variant="caption" color="muted" numberOfLines={1}>
                {[p.role_label, p.employee_code].filter(Boolean).join(" · ")}
              </T>
            </View>
          </View>
          <View style={s.divider} />
          <ListRow icon="user-check" label="Primary supervisor" value={d.primary_supervisor?.name ?? "Not assigned"} testID="employee-primary-supervisor" />
          {d.additional_supervisors?.length ? (
            <ListRow icon="users" label="Additional supervisors" value={d.additional_supervisors.map((a) => a.name).join(", ")} testID="employee-additional-supervisors" />
          ) : null}
          <ListRow icon="map-pin" label="Region" value={p.regions.map((r) => r.name).join(", ") || "No region"} />
          <ListRow icon="phone" label="Phone" value={p.phone} last />
        </Card>
      </Animated.View>
    </>
  );
}

// ---------------- Supervisor ----------------
function SupervisorHome({ d }: { d: Dash }) {
  const router = useRouter();
  const { capabilities } = useSession();
  const [q, setQ] = useState("");
  const team = (d.team ?? []).filter((p) => {
    const t = q.trim().toLowerCase();
    return !t || p.name.toLowerCase().includes(t) || (p.employee_code ?? "").toLowerCase().includes(t);
  });
  const additional = (d.team ?? []).filter((t) => t.relation === "additional").length;
  return (
    <>
      <PushPrompt />
      <NeedsAttention />
      <PerformanceCard />
      <View style={{ flexDirection: "row", flexWrap: "wrap", gap: space.sm }}>
        <Shortcut icon="inbox" label="Approvals" onPress={() => router.push("/approvals")} testID="shortcut-approvals" />
        <Shortcut icon="shuffle" label="Workload" onPress={() => router.push("/workload")} testID="shortcut-workload" />
        <Shortcut icon="file-text" label="Summaries" onPress={() => router.push("/summaries")} testID="shortcut-summaries" />
        <Shortcut icon="map" label="Live map" onPress={() => router.push("/live")} testID="shortcut-live-map" />
        <Shortcut icon="calendar" label="Visits" onPress={() => router.push("/visits")} testID="shortcut-visits" />
        <Shortcut icon="briefcase" label="Customers" onPress={() => router.push("/customers")} testID="shortcut-customers" />
        <Shortcut icon="check-square" label="Follow-ups" onPress={() => router.push("/follow-ups")} testID="shortcut-follow-ups" />
        <Shortcut icon="check-circle" label="Plan approvals" onPress={() => router.push("/plans-approval")} testID="shortcut-plan-approvals" />
        <Shortcut icon="clipboard" label="Attendance" onPress={() => router.push("/attendance")} testID="shortcut-attendance" />
        <Shortcut icon="alert-triangle" label="Exceptions" onPress={() => router.push("/exceptions")} testID="shortcut-exceptions" />
        <Shortcut icon="git-merge" label="Organization" onPress={() => router.push("/org")} testID="shortcut-organization" />
      </View>
      <Card testID="supervisor-team-card">
        <T variant="caption" color="muted">
          Team size
        </T>
        <T variant="display" testID="supervisor-team-count">
          {d.team_count}
        </T>
        <T variant="caption" color="muted">
          {d.team_count! - additional} primary · {additional} additional
          {d.regions?.length ? ` · ${d.regions.map((r) => r.name).join(", ")}` : ""}
        </T>
      </Card>
      <View style={{ gap: space.md }}>
        <SectionTitle
          right={
            capabilities.add_user ? (
              <Button label="Add" icon="user-plus" compact variant="secondary" onPress={() => router.push("/person-form")} testID="supervisor-add-person-button" />
            ) : undefined
          }
        >
          My team
        </SectionTitle>
        <SearchBox value={q} onChangeText={setQ} placeholder="Search team" testID="supervisor-team-search-input" />
        {team.length === 0 ? (
          <EmptyState icon="users" title={d.team?.length ? "No matches" : "No team members yet"} body={d.team?.length ? "Try a different name." : "People assigned to you will appear here."} testID="supervisor-team-empty" />
        ) : (
          <View style={{ gap: space.sm }} testID="supervisor-team-list">
            {team.map((p) => (
              <PersonRow key={p.id} person={p} onPress={() => router.push(`/person/${p.id}`)} />
            ))}
          </View>
        )}
      </View>
    </>
  );
}

// ---------------- Regional manager ----------------
function RegionCard({ r, onPress }: { r: RegionStat; onPress: () => void }) {
  const s = useStyles();
  return (
    <View style={s.regionCard}>
      <ListRow icon="map" label={r.name} onPress={onPress} testID={`region-card-${r.name.toLowerCase()}`} last />
      <T variant="caption" color="muted" style={{ marginTop: -space.xs }} numberOfLines={1}>
        {r.description}
      </T>
      <View style={s.regionStats}>
        <View style={s.regionStat}>
          <T variant="metric" testID={`region-${r.name.toLowerCase()}-supervisor-count`}>
            {r.supervisor_count}
          </T>
          <T variant="caption" color="muted">
            Supervisors
          </T>
        </View>
        <View style={s.regionStat}>
          <T variant="metric" testID={`region-${r.name.toLowerCase()}-employee-count`}>
            {r.employee_count}
          </T>
          <T variant="caption" color="muted">
            Field employees
          </T>
        </View>
      </View>
    </View>
  );
}

function RMHome({ d }: { d: Dash }) {
  const router = useRouter();
  const { capabilities } = useSession();
  return (
    <>
      <PushPrompt />
      <NeedsAttention />
      <PerformanceCard />
      <View style={{ flexDirection: "row", gap: space.md }}>
        <Metric label="Supervisors" value={d.supervisor_count ?? 0} icon="user-check" testID="rm-supervisor-total" />
        <Metric label="Field employees" value={d.employee_count ?? 0} icon="users" testID="rm-employee-total" />
      </View>
      <View style={{ gap: space.md }}>
        <SectionTitle>My regions</SectionTitle>
        {d.regions?.length ? (
          d.regions.map((r) => <RegionCard key={r.id} r={r} onPress={() => router.push(`/people?region=${r.id}`)} />)
        ) : (
          <EmptyState icon="map" title="No regions assigned" body="Ask your admin to assign regions to you." testID="rm-regions-empty" />
        )}
      </View>
      <View style={{ gap: space.sm }}>
        <SectionTitle>Shortcuts</SectionTitle>
        <View style={{ flexDirection: "row", flexWrap: "wrap", gap: space.sm }}>
          <Shortcut icon="file-text" label="Summaries" onPress={() => router.push("/summaries")} testID="shortcut-summaries" />
          <Shortcut icon="git-merge" label="Organization" onPress={() => router.push("/org")} testID="shortcut-organization" />
          <Shortcut icon="calendar" label="Visits" onPress={() => router.push("/visits")} testID="shortcut-visits" />
          <Shortcut icon="briefcase" label="Customers" onPress={() => router.push("/customers")} testID="shortcut-customers" />
          <Shortcut icon="check-square" label="Follow-ups" onPress={() => router.push("/follow-ups")} testID="shortcut-follow-ups" />
        <Shortcut icon="check-circle" label="Plan approvals" onPress={() => router.push("/plans-approval")} testID="shortcut-plan-approvals" />
          <Shortcut icon="clipboard" label="Attendance" onPress={() => router.push("/attendance")} testID="shortcut-attendance" />
          <Shortcut icon="alert-triangle" label="Exceptions" onPress={() => router.push("/exceptions")} testID="shortcut-exceptions" />
          <Shortcut icon="navigation" label="Route history" onPress={() => router.push("/route")} testID="shortcut-route-history" />
          {capabilities.manage_regions ? <Shortcut icon="target" label="Geofences" onPress={() => router.push("/geofences")} testID="shortcut-geofences" /> : null}
          {capabilities.manage_regions ? <Shortcut icon="sliders" label="Tracking settings" onPress={() => router.push("/tracking-settings")} testID="shortcut-tracking-settings" /> : null}
          <Shortcut icon="users" label="People" onPress={() => router.push("/people")} testID="shortcut-people" />
          {capabilities.add_user ? <Shortcut icon="user-plus" label="Add person" onPress={() => router.push("/person-form")} testID="shortcut-add-person" /> : null}
        </View>
      </View>
    </>
  );
}

// ---------------- Admin / Super Admin ----------------
const ROLE_ICONS: Record<Role, IconName> = {
  super_admin: "shield",
  admin: "briefcase",
  regional_manager: "map",
  supervisor: "user-check",
  field_employee: "navigation",
};

function AdminHome({ d }: { d: Dash }) {
  const router = useRouter();
  const { capabilities } = useSession();
  const s = useStyles();
  const isSuper = d.kind === "super_admin";
  return (
    <>
      <Card testID="company-summary-card">
        <View style={{ flexDirection: "row", alignItems: "center", gap: space.sm, flexWrap: "wrap" }}>
          <T variant="heading" style={{ flexShrink: 1 }} testID="company-summary-name">
            {d.company.name}
          </T>
          {d.company.is_demo ? <Badge label="Demo" tone="demo" testID="company-summary-demo-badge" /> : null}
        </View>
        <T variant="caption" color="muted" style={{ marginTop: space.xs }} testID="company-summary-meta">
          {d.company.timezone} · {d.company.currency} · {d.total_users} active {d.total_users === 1 ? "person" : "people"}
          {d.inactive_users ? ` · ${d.inactive_users} inactive` : ""}
        </T>
      </Card>

      <PushPrompt />
      <NeedsAttention />
      <PerformanceCard />
      {!d.has_team ? (
        <Card testID="no-team-card">
          <EmptyState
            icon="user-plus"
            title="No team members yet"
            body="Add admins, managers, supervisors and field employees to build your organisation."
            action={<Button label="Add your first employee" icon="user-plus" onPress={() => router.push("/person-form")} testID="add-first-employee-button" />}
          />
        </Card>
      ) : null}

      <View>
        <SectionTitle>People by role</SectionTitle>
        <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: space.md, paddingRight: space.lg }} style={{ marginHorizontal: -space.lg, paddingHorizontal: space.lg }}>
          {(Object.keys(ROLE_LABELS) as Role[]).map((r) => (
            <View key={r} style={{ width: 128 }}>
              <Metric label={ROLE_LABELS[r]} value={d.role_counts?.[r] ?? 0} icon={ROLE_ICONS[r]} testID={`role-count-${r}`} />
            </View>
          ))}
        </ScrollView>
      </View>

      <View style={{ gap: space.sm }}>
        <SectionTitle>Quick actions</SectionTitle>
        <View style={{ flexDirection: "row", flexWrap: "wrap", gap: space.sm }}>
          {capabilities.add_user ? <Shortcut icon="user-plus" label="Add person" onPress={() => router.push("/person-form")} testID="shortcut-add-person" /> : null}
          <Shortcut icon="file-text" label="Summaries" onPress={() => router.push("/summaries")} testID="shortcut-summaries" />
          <Shortcut icon="git-merge" label="Organization" onPress={() => router.push("/org")} testID="shortcut-organization" />
          <Shortcut icon="calendar" label="Visits" onPress={() => router.push("/visits")} testID="shortcut-visits" />
          <Shortcut icon="briefcase" label="Customers" onPress={() => router.push("/customers")} testID="shortcut-customers" />
          <Shortcut icon="check-square" label="Follow-ups" onPress={() => router.push("/follow-ups")} testID="shortcut-follow-ups" />
        <Shortcut icon="check-circle" label="Plan approvals" onPress={() => router.push("/plans-approval")} testID="shortcut-plan-approvals" />
          <Shortcut icon="clipboard" label="Attendance" onPress={() => router.push("/attendance")} testID="shortcut-attendance" />
          <Shortcut icon="alert-triangle" label="Exceptions" onPress={() => router.push("/exceptions")} testID="shortcut-exceptions" />
          <Shortcut icon="navigation" label="Route history" onPress={() => router.push("/route")} testID="shortcut-route-history" />
          {capabilities.manage_regions ? <Shortcut icon="target" label="Geofences" onPress={() => router.push("/geofences")} testID="shortcut-geofences" /> : null}
          {capabilities.manage_regions ? <Shortcut icon="sliders" label="Tracking settings" onPress={() => router.push("/tracking-settings")} testID="shortcut-tracking-settings" /> : null}
          <Shortcut icon="users" label="People" onPress={() => router.push("/people")} testID="shortcut-people" />
          {capabilities.manage_regions ? <Shortcut icon="map" label="Regions" onPress={() => router.push("/regions")} testID="shortcut-regions" /> : null}
          {!isSuper && capabilities.view_audit ? <Shortcut icon="activity" label="Audit log" onPress={() => router.push("/audit")} testID="shortcut-audit-log" /> : null}
          {!isSuper && capabilities.manage_permissions ? <Shortcut icon="sliders" label="Permissions" onPress={() => router.push("/permissions")} testID="shortcut-permissions" /> : null}
        </View>
      </View>

      <View>
        <SectionTitle>Regions</SectionTitle>
        <Card testID="region-breakdown">
          {(d.regions ?? []).map((r, i) => (
            <View key={r.id} style={[s.breakRow, i > 0 && s.breakBorder]} testID={`region-breakdown-${r.name.toLowerCase()}`}>
              <View style={{ flex: 1, minWidth: 0 }}>
                <T variant="bodyStrong" numberOfLines={1}>
                  {r.name}
                </T>
                <T variant="caption" color="muted" numberOfLines={1}>
                  {r.regional_managers.map((m) => m.name).join(", ") || "No regional manager"}
                </T>
              </View>
              <T variant="caption" color="onSurfaceSecondary" style={{ textAlign: "right" }}>
                {r.supervisor_count} sup · {r.employee_count} emp
              </T>
            </View>
          ))}
          {d.unassigned && (d.unassigned.supervisor_count || d.unassigned.employee_count) ? (
            <View style={[s.breakRow, (d.regions ?? []).length > 0 && s.breakBorder]} testID="region-breakdown-unassigned">
              <View style={{ flex: 1, minWidth: 0 }}>
                <T variant="bodyStrong">No region</T>
                <T variant="caption" color="muted">
                  Reports directly to an Admin
                </T>
              </View>
              <T variant="caption" color="onSurfaceSecondary">
                {d.unassigned.supervisor_count} sup · {d.unassigned.employee_count} emp
              </T>
            </View>
          ) : null}
          {!(d.regions ?? []).length && !(d.unassigned?.supervisor_count || d.unassigned?.employee_count) ? (
            <T color="muted">No regions yet.</T>
          ) : null}
        </Card>
      </View>

      {isSuper ? (
        <View style={{ gap: space.sm }} testID="system-section">
          <SectionTitle>System</SectionTitle>
          <View style={{ flexDirection: "row", flexWrap: "wrap", gap: space.sm }}>
            <Shortcut icon="settings" label="Company settings" onPress={() => router.push("/company")} testID="shortcut-company-settings" />
            <Shortcut icon="sliders" label="Permissions" onPress={() => router.push("/permissions")} testID="shortcut-permissions" />
            <Shortcut icon="activity" label="Audit log" onPress={() => router.push("/audit")} testID="shortcut-audit-log" />
          </View>
        </View>
      ) : null}
    </>
  );
}

export default function Home() {
  const { session, refresh } = useAuth();
  const { data, isLoading, error, refetch, isRefetching } = useDashboard();
  const [switcher, setSwitcher] = useState(false);
  const { colors } = useTheme();
  const isManager = !!session?.capabilities.view_people;

  const onRefresh = () => {
    refetch();
    refresh();
  };

  return (
    <View style={{ flex: 1, backgroundColor: colors.surface }} testID={`home-${session?.user.role}`}>
      <HomeHeader onSwitch={isManager ? () => setSwitcher(true) : undefined} />
      {isLoading ? (
        <Loading />
      ) : error || !data ? (
        <ErrorState message={(error as Error)?.message ?? "Unknown error"} onRetry={refetch} />
      ) : (
        <Body onRefresh={onRefresh} refreshing={isRefetching}>
          {data.kind === "employee" ? <EmployeeHome d={data} /> : null}
          {data.kind === "supervisor" ? <SupervisorHome d={data} /> : null}
          {data.kind === "regional_manager" ? <RMHome d={data} /> : null}
          {data.kind === "admin" || data.kind === "super_admin" ? <AdminHome d={data} /> : null}
        </Body>
      )}
      {isManager ? <TeamSwitcher visible={switcher} onClose={() => setSwitcher(false)} /> : null}
    </View>
  );
}

const useStyles = makeStyles((c) => ({
  header: { backgroundColor: c.surface, paddingHorizontal: space.lg, paddingBottom: space.md, borderBottomWidth: 1, borderBottomColor: c.divider },
  headerRow: { flexDirection: "row", alignItems: "center", gap: space.md },
  metaRow: { flexDirection: "row", alignItems: "center", gap: space.sm, marginTop: space.xs, flexWrap: "wrap" },
  divider: { height: 1, backgroundColor: c.divider, marginVertical: space.md },
  metric: {
    flex: 1,
    backgroundColor: c.surfaceSecondary,
    borderRadius: radius.lg,
    borderWidth: 1,
    borderColor: c.border,
    padding: space.lg,
    gap: space.xs,
    minHeight: 120,
  },
  metricIcon: { width: 30, height: 30, borderRadius: 15, backgroundColor: c.brandTertiary, alignItems: "center", justifyContent: "center", marginBottom: space.xs },
  shortcutWrap: { flexGrow: 1, flexBasis: "46%" },
  shortcut: {
    flexDirection: "row",
    alignItems: "center",
    gap: space.sm,
    minHeight: 56,
    backgroundColor: c.surfaceSecondary,
    borderRadius: radius.md,
    borderWidth: 1,
    borderColor: c.border,
    paddingHorizontal: space.md,
  },
  regionCard: { backgroundColor: c.surfaceSecondary, borderRadius: radius.lg, borderWidth: 1, borderColor: c.border, padding: space.lg, paddingTop: space.sm },
  regionStats: { flexDirection: "row", gap: space.md, marginTop: space.md },
  regionStat: { flex: 1, backgroundColor: c.surfaceTertiary, borderRadius: radius.md, padding: space.md },
  breakRow: { flexDirection: "row", alignItems: "center", gap: space.md, paddingVertical: space.md },
  breakBorder: { borderTopWidth: 1, borderTopColor: c.divider },
}));
