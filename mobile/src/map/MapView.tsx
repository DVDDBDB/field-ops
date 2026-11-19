// Native (Expo Go + builds): Google Maps JS hosted in a WebView, so no native Maps SDK config is needed.
import { useCallback, useMemo, useRef, useState } from "react";
import { View } from "react-native";
import { WebView } from "react-native-webview";

const WV = WebView as any; // webview typings lag the React 19 types

import { useTheme } from "@/src/theme";
import { buildMapHtml, handleMapMessage, MapProps, MapUnavailable, MAPS_KEY, useMapBridge } from "./shared";

export default function MapView(props: MapProps) {
  const { scheme } = useTheme();
  const ref = useRef<any>(null);
  const [ready, setReady] = useState(false);
  const [failed, setFailed] = useState(false);
  const html = useMemo(() => (MAPS_KEY ? buildMapHtml(MAPS_KEY, scheme === "dark") : ""), [scheme]);
  const post = useCallback((m: object) => {
    ref.current?.injectJavaScript(`window.postMessage(${JSON.stringify(JSON.stringify(m))}, "*"); true;`);
  }, []);
  useMapBridge(props, post, ready);

  if (!MAPS_KEY || failed) return <MapUnavailable />;
  return (
    <View style={{ flex: 1 }} testID={props.testID}>
      <WV
        ref={ref}
        key={scheme}
        originWhitelist={["*"]}
        source={{ html, baseUrl: process.env.EXPO_PUBLIC_BACKEND_URL }}
        onLoadStart={() => setReady(false)}
        onMessage={(e: any) => handleMapMessage(e.nativeEvent.data, props, setReady, setFailed)}
        onError={() => setFailed(true)}
        javaScriptEnabled
        style={{ flex: 1, backgroundColor: "transparent" }}
      />
    </View>
  );
}
