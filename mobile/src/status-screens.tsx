import { ActivityIndicator, View } from "react-native";

import { useTheme } from "@/src/theme";
import { Button, EmptyState, space } from "@/src/ui";

export function Splash() {
  const { colors } = useTheme();
  return (
    <View testID="app-splash" style={{ flex: 1, alignItems: "center", justifyContent: "center", backgroundColor: colors.surface }}>
      <ActivityIndicator color={colors.brandPrimary} size="large" />
    </View>
  );
}

export function OfflineScreen({ onRetry }: { onRetry: () => void }) {
  const { colors } = useTheme();
  return (
    <View style={{ flex: 1, justifyContent: "center", backgroundColor: colors.surface, padding: space.xl }}>
      <EmptyState
        icon="wifi-off"
        title="You're offline"
        body="We couldn't reach FieldPilot. Your session is kept — retry when you're back online."
        action={<Button label="Retry" icon="refresh-cw" onPress={onRetry} testID="offline-retry-button" />}
      />
    </View>
  );
}
