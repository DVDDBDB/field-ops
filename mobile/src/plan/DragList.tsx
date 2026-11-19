// Drag-to-reorder list built on PanResponder (works on web, iOS and Android) with up/down fallbacks.
import { ReactNode, useRef, useState } from "react";
import { Animated, PanResponder, PanResponderInstance, Pressable, View } from "react-native";

import { useTheme } from "@/src/theme";
import { Icon, radius } from "@/src/ui";

type Props<T> = {
  items: T[];
  keyOf: (t: T) => string;
  render: (t: T, index: number) => ReactNode;
  onReorder: (keys: string[]) => void;
  canMove?: (t: T) => boolean;
  onDragActive?: (active: boolean) => void;
  testID?: string;
};

function move<T>(arr: T[], from: number, to: number): T[] {
  const next = [...arr];
  const [x] = next.splice(from, 1);
  next.splice(to, 0, x);
  return next;
}

const FALLBACK_H = 80;

export function DragList<T>({ items, keyOf, render, onReorder, canMove = () => true, onDragActive, testID }: Props<T>) {
  const { colors } = useTheme();
  const heights = useRef<Record<string, number>>({});
  const dy = useRef(new Animated.Value(0)).current;
  const [drag, setDrag] = useState<{ from: number; to: number } | null>(null);
  const dragRef = useRef<{ from: number; to: number } | null>(null);
  // Latest props for the long-lived responders (created once per row key, never during a gesture).
  const live = useRef({ items, keyOf, onReorder, onDragActive });
  live.current = { items, keyOf, onReorder, onDragActive };
  const responders = useRef<Record<string, PanResponderInstance>>({});

  const h = (i: number) => heights.current[live.current.keyOf(live.current.items[i])] ?? FALLBACK_H;
  const targetFor = (from: number, d: number) => {
    const n = live.current.items.length;
    let to = from;
    let acc = 0;
    if (d > 0) {
      for (let i = from + 1; i < n && d > acc + h(i) / 2; i++) {
        acc += h(i);
        to = i;
      }
    } else {
      for (let i = from - 1; i >= 0 && -d > acc + h(i) / 2; i--) {
        acc += h(i);
        to = i;
      }
    }
    return to;
  };

  const finish = () => {
    const d = dragRef.current;
    dragRef.current = null;
    setDrag(null);
    dy.setValue(0);
    live.current.onDragActive?.(false);
    if (d && d.from !== d.to) {
      const { items: it, keyOf: k } = live.current;
      live.current.onReorder(move(it, d.from, d.to).map(k));
    }
  };

  const responderFor = (key: string) => {
    if (!responders.current[key]) {
      responders.current[key] = PanResponder.create({
        onStartShouldSetPanResponder: () => true,
        onStartShouldSetPanResponderCapture: () => true,
        onMoveShouldSetPanResponder: () => true,
        onMoveShouldSetPanResponderCapture: () => true,
        onPanResponderTerminationRequest: () => false,
        onShouldBlockNativeResponder: () => true,
        onPanResponderGrant: () => {
          const from = live.current.items.findIndex((t) => live.current.keyOf(t) === key);
          dy.setValue(0);
          dragRef.current = { from, to: from };
          setDrag(dragRef.current);
          live.current.onDragActive?.(true);
        },
        onPanResponderMove: (_, g) => {
          const cur = dragRef.current;
          if (!cur) return;
          dy.setValue(g.dy);
          const to = targetFor(cur.from, g.dy);
          if (to !== cur.to) {
            dragRef.current = { from: cur.from, to };
            setDrag(dragRef.current);
          }
        },
        onPanResponderRelease: finish,
        onPanResponderTerminate: finish,
      });
    }
    return responders.current[key];
  };

  const shiftFor = (i: number) => {
    if (!drag || i === drag.from) return 0;
    const hh = h(drag.from);
    if (drag.from < i && i <= drag.to) return -hh;
    if (drag.to <= i && i < drag.from) return hh;
    return 0;
  };

  return (
    <View testID={testID}>
      {items.map((t, i) => {
        const k = keyOf(t);
        const movable = canMove(t);
        const active = drag?.from === i;
        return (
          <Animated.View
            key={k}
            onLayout={(e) => (heights.current[k] = e.nativeEvent.layout.height)}
            style={{ paddingBottom: 8, transform: [{ translateY: active ? dy : shiftFor(i) }], zIndex: active ? 10 : 0, opacity: active ? 0.92 : 1 }}
          >
            <View style={{ flexDirection: "row", alignItems: "stretch", borderRadius: radius.lg, backgroundColor: active ? colors.brandTertiary : "transparent" }}>
              {movable ? (
                <View style={{ width: 44, alignItems: "center", justifyContent: "center" }}>
                  <Pressable onPress={() => i > 0 && onReorder(move(items, i, i - 1).map(keyOf))} hitSlop={4} testID={`drag-up-${k}`} accessibilityLabel="Move up" style={{ width: 44, height: 36, alignItems: "center", justifyContent: "center" }}>
                    <Icon name="chevron-up" size={18} color="muted" />
                  </Pressable>
                  <View {...responderFor(k).panHandlers} testID={`drag-handle-${k}`} accessibilityLabel="Drag to reorder" style={{ width: 44, height: 44, alignItems: "center", justifyContent: "center", cursor: "grab", touchAction: "none", userSelect: "none" } as any}>
                    <Icon name="menu" size={18} color="onSurfaceSecondary" />
                  </View>
                  <Pressable onPress={() => i < items.length - 1 && onReorder(move(items, i, i + 1).map(keyOf))} hitSlop={4} testID={`drag-down-${k}`} accessibilityLabel="Move down" style={{ width: 44, height: 36, alignItems: "center", justifyContent: "center" }}>
                    <Icon name="chevron-down" size={18} color="muted" />
                  </Pressable>
                </View>
              ) : (
                <View style={{ width: 44 }} />
              )}
              <View style={{ flex: 1, minWidth: 0 }}>{render(t, i)}</View>
            </View>
          </Animated.View>
        );
      })}
    </View>
  );
}
