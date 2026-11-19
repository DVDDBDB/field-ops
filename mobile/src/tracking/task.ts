// Background location task. Must be defined at module top level and imported by the root layout,
// so the OS can wake the JS runtime and deliver fixes while the app is backgrounded (installable builds only).
import * as Location from "expo-location";
import * as TaskManager from "expo-task-manager";
import { Platform } from "react-native";

import { BG_TASK, enqueue, flush } from "@/src/tracking/engine";

if (Platform.OS !== "web") {
  TaskManager.defineTask<{ locations: Location.LocationObject[] }>(BG_TASK, async ({ data, error }) => {
    if (error || !data?.locations?.length) return;
    for (const loc of data.locations) await enqueue(loc, "background");
    await flush();
  });
}
