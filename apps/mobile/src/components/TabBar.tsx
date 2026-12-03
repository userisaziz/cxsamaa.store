import { Pressable, StyleSheet, Text, View } from "react-native";
import { Glyph, type GlyphName } from "./Glyph";
import { colors, fonts, space } from "../theme/tokens";

export interface Tab<K extends string> {
  key: K;
  label: string;
  glyph: GlyphName;
}

/** Bottom navigation: the current tab is ink, the others muted. */
export function TabBar<K extends string>({ tabs, current, onChange }: { tabs: Tab<K>[]; current: K; onChange: (k: K) => void }) {
  return (
    <View style={styles.bar} accessibilityRole="tablist">
      {tabs.map((t) => {
        const on = t.key === current;
        return (
          <Pressable
            key={t.key}
            accessibilityRole="tab"
            accessibilityState={{ selected: on }}
            onPress={() => onChange(t.key)}
            style={styles.tab}
          >
            <Glyph name={t.glyph} color={on ? colors.ink : colors.mutedSoft} />
            <Text style={[styles.label, on && styles.labelOn]}>{t.label}</Text>
          </Pressable>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  bar: {
    flexDirection: "row",
    backgroundColor: colors.panel,
    borderTopWidth: 1,
    borderTopColor: colors.rule,
    paddingBottom: space.base,
    paddingTop: space.xs,
  },
  tab: { flex: 1, alignItems: "center", gap: 4, paddingVertical: space.xs, minHeight: 48 },
  label: { fontFamily: fonts.body, fontSize: 12, color: colors.mutedSoft },
  labelOn: { color: colors.ink, fontWeight: "500" },
});
