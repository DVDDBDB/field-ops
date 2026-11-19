import * as Clipboard from "expo-clipboard";
import { View } from "react-native";

import { useTheme } from "@/src/theme";
import { useToast } from "@/src/toast";
import { Button, radius, Sheet, space, T } from "@/src/ui";

export function TempPasswordSheet({ password, name, onClose }: { password: string | null; name: string; onClose: () => void }) {
  const { colors } = useTheme();
  const toast = useToast();
  return (
    <Sheet visible={!!password} onClose={onClose} title="Temporary password" testID="temp-password-sheet">
      <T color="muted">
        Share this with {name}. It is shown only once. They will be asked to set their own password at first sign-in.
      </T>
      <View style={{ marginVertical: space.lg, padding: space.lg, borderRadius: radius.md, backgroundColor: colors.brandTertiary, alignItems: "center" }}>
        <T variant="title" color="onBrandTertiary" selectable testID="temp-password-value">
          {password}
        </T>
      </View>
      <View style={{ gap: space.sm }}>
        <Button
          label="Copy password"
          variant="outline"
          icon="copy"
          testID="temp-password-copy-button"
          onPress={async () => {
            if (password) await Clipboard.setStringAsync(password);
            toast("Copied to clipboard");
          }}
        />
        <Button label="Done" testID="temp-password-done-button" onPress={onClose} />
      </View>
    </Sheet>
  );
}

