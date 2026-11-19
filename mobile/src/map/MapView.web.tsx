// Web: Google Maps JS inside a sandboxed srcdoc iframe (same bridge as native WebView).
import { createElement, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { View } from "react-native";

import { useTheme } from "@/src/theme";
import { buildMapHtml, handleMapMessage, MapProps, MapUnavailable, MAPS_KEY, useMapBridge } from "./shared";

export default function MapView(props: MapProps) {
  const { scheme } = useTheme();
  const frame = useRef<any>(null);
  const [ready, setReady] = useState(false);
  const [failed, setFailed] = useState(false);
  const html = useMemo(() => (MAPS_KEY ? buildMapHtml(MAPS_KEY, scheme === "dark") : ""), [scheme]);
  const propsRef = useRef(props);
  propsRef.current = props;

  useEffect(() => {
    setReady(false);
  }, [html]);

  useEffect(() => {
    const onMessage = (e: MessageEvent) => {
      if (!frame.current || e.source !== frame.current.contentWindow || !e.data?.__fp) return;
      handleMapMessage(e.data.data, propsRef.current, setReady, setFailed);
    };
    window.addEventListener("message", onMessage);
    return () => window.removeEventListener("message", onMessage);
  }, []);

  const post = useCallback((m: object) => frame.current?.contentWindow?.postMessage(JSON.stringify(m), "*"), []);
  useMapBridge(props, post, ready);

  if (!MAPS_KEY || failed) return <MapUnavailable />;
  return (
    <View style={{ flex: 1 }} testID={props.testID}>
      {createElement("iframe", {
        ref: frame,
        srcDoc: html,
        title: "map",
        style: { border: 0, width: "100%", height: "100%" },
      })}
    </View>
  );
}
