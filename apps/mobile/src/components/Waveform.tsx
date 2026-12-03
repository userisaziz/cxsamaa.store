import { useEffect, useRef } from "react";
import { Animated, Easing, Platform, StyleSheet, View } from "react-native";
import { colors } from "../theme/tokens";

const BARS = 41;

/** Bars that rise with the live input level and fall back to a thin line when quiet or paused. */
export function Waveform({ active, level }: { active: boolean; level: () => Promise<number> }) {
  const heights = useRef(Array.from({ length: BARS }, () => new Animated.Value(0.04))).current;
  const history = useRef<number[]>(Array(BARS).fill(0.04));

  useEffect(() => {
    if (!active) {
      heights.forEach((h) => Animated.timing(h, { toValue: 0.04, duration: 300, useNativeDriver: Platform.OS !== "web" }).start());
      history.current = Array(BARS).fill(0.04);
      return;
    }
    let live = true;
    const id = setInterval(async () => {
      const l = Math.max(0.04, await level().catch(() => 0));
      if (!live) return;
      // The newest reading enters at the centre and moves outward, like a sound spreading.
      history.current = [l, ...history.current.slice(0, Math.floor(BARS / 2))];
      heights.forEach((h, i) => {
        const d = Math.abs(i - Math.floor(BARS / 2));
        Animated.timing(h, {
          toValue: history.current[d] ?? 0.04,
          duration: 120,
          easing: Easing.out(Easing.quad),
          useNativeDriver: Platform.OS !== "web",
        }).start();
      });
    }, 120);
    return () => {
      live = false;
      clearInterval(id);
    };
  }, [active, level, heights]);

  return (
    <View style={styles.row} accessibilityElementsHidden importantForAccessibility="no-hide-descendants">
      {heights.map((h, i) => (
        <Animated.View
          key={i}
          style={[styles.bar, { transform: [{ scaleY: h }], opacity: active ? 1 : 0.5 }]}
        />
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  row: { height: 96, flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 4 },
  bar: { width: 3, height: 96, borderRadius: 2, backgroundColor: colors.ink2 },
});
