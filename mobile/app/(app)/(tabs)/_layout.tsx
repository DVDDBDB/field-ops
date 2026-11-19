import Feather from "@react-native-vector-icons/feather";
import { Tabs } from "expo-router";
import { NativeTabs } from "expo-router/unstable-native-tabs";
import { Platform } from "react-native";

import { useSession } from "@/src/auth";
import { useTheme } from "@/src/theme";
import { fonts } from "@/src/ui";

// Hidden tabs stay routable (expo-router 58 makes `href: null` screens unreachable), only the button is hidden.
const HIDE = { tabBarButton: () => null, tabBarItemStyle: { display: "none" as const } };

const isLiquidGlass = Platform.OS === "ios" && parseInt(String(Platform.Version), 10) >= 26;

export default function TabsLayout() {
  const { capabilities } = useSession();
  const { colors } = useTheme();
  const managers = capabilities.view_people;

  if (isLiquidGlass) {
    return (
      <NativeTabs tintColor={colors.brandPrimary}>
        <NativeTabs.Trigger name="home">
          <NativeTabs.Trigger.Icon sf={{ default: "house", selected: "house.fill" }} />
          <NativeTabs.Trigger.Label>Home</NativeTabs.Trigger.Label>
        </NativeTabs.Trigger>
        <NativeTabs.Trigger name="visits" hidden={managers}>
          <NativeTabs.Trigger.Icon sf={{ default: "calendar", selected: "calendar" }} />
          <NativeTabs.Trigger.Label>Visits</NativeTabs.Trigger.Label>
        </NativeTabs.Trigger>
        <NativeTabs.Trigger name="customers" hidden={managers}>
          <NativeTabs.Trigger.Icon sf={{ default: "briefcase", selected: "briefcase.fill" }} />
          <NativeTabs.Trigger.Label>Customers</NativeTabs.Trigger.Label>
        </NativeTabs.Trigger>
        <NativeTabs.Trigger name="live" hidden={!managers}>
          <NativeTabs.Trigger.Icon sf={{ default: "map", selected: "map.fill" }} />
          <NativeTabs.Trigger.Label>Live</NativeTabs.Trigger.Label>
        </NativeTabs.Trigger>
        <NativeTabs.Trigger name="people" hidden={!managers}>
          <NativeTabs.Trigger.Icon sf={{ default: "person.2", selected: "person.2.fill" }} />
          <NativeTabs.Trigger.Label>People</NativeTabs.Trigger.Label>
        </NativeTabs.Trigger>
        <NativeTabs.Trigger name="org" hidden>
          <NativeTabs.Trigger.Label>Org</NativeTabs.Trigger.Label>
        </NativeTabs.Trigger>
        <NativeTabs.Trigger name="profile">
          <NativeTabs.Trigger.Icon sf={{ default: "person.crop.circle", selected: "person.crop.circle.fill" }} />
          <NativeTabs.Trigger.Label>Profile</NativeTabs.Trigger.Label>
        </NativeTabs.Trigger>
      </NativeTabs>
    );
  }

  return (
    <Tabs
      screenOptions={{
        headerShown: false,
        tabBarActiveTintColor: colors.brandPrimary,
        tabBarInactiveTintColor: colors.muted,
        tabBarStyle: {
          backgroundColor: colors.surfaceSecondary,
          borderTopColor: colors.border,
          ...(Platform.OS === "web" ? { height: 64 } : {}),
        },
        tabBarItemStyle: { alignSelf: "center" },
        tabBarLabelStyle: { fontFamily: fonts.semibold, fontSize: 11 },
      }}
    >
      <Tabs.Screen
        name="home"
        options={{ title: "Home", tabBarButtonTestID: "tab-home", tabBarIcon: ({ color, size }) => <Feather name="home" color={color} size={size - 2} /> }}
      />
      <Tabs.Screen
        name="visits"
        options={{
          title: "Visits",
          ...(managers ? HIDE : {}),
          tabBarButtonTestID: "tab-visits",
          tabBarIcon: ({ color, size }) => <Feather name="calendar" color={color} size={size - 2} />,
        }}
      />
      <Tabs.Screen
        name="customers"
        options={{
          title: "Customers",
          ...(managers ? HIDE : {}),
          tabBarButtonTestID: "tab-customers",
          tabBarIcon: ({ color, size }) => <Feather name="briefcase" color={color} size={size - 2} />,
        }}
      />
      <Tabs.Screen
        name="live"
        options={{
          title: "Live",
          ...(managers ? {} : HIDE),
          tabBarButtonTestID: "tab-live",
          tabBarIcon: ({ color, size }) => <Feather name="map" color={color} size={size - 2} />,
        }}
      />
      <Tabs.Screen
        name="people"
        options={{
          title: "People",
          ...(managers ? {} : HIDE),
          tabBarButtonTestID: "tab-people",
          tabBarIcon: ({ color, size }) => <Feather name="users" color={color} size={size - 2} />,
        }}
      />
      <Tabs.Screen
        name="org"
        options={{
          title: "Org",
          ...HIDE,
          tabBarButtonTestID: "tab-org",
          tabBarIcon: ({ color, size }) => <Feather name="git-merge" color={color} size={size - 2} />,
        }}
      />
      <Tabs.Screen
        name="profile"
        options={{ title: "Profile", tabBarButtonTestID: "tab-profile", tabBarIcon: ({ color, size }) => <Feather name="user" color={color} size={size - 2} /> }}
      />
    </Tabs>
  );
}
