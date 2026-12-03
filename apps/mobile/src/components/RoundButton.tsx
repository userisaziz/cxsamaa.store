import { Pressable, StyleSheet, Text, View } from "react-native";
import { Glyph, type GlyphName } from "./Glyph";
import { colors, fonts, space } from "../theme/tokens";

interface Props {
  glyph: GlyphName;
  label: string;
  primary?: boolean;
  disabled?: boolean;
  onPress: () => void;
}

/** A round control with its label beneath: the primary is a large ink disc, the rest are quiet. */
export function RoundButton({ glyph, label, primary, disabled, onPress }: Props) {
  const size = primary ? 76 : 56;
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={label}
      accessibilityState={{ disabled: !!disabled }}
      disabled={disabled}
      onPress={onPress}
      style={({ pressed }) => [styles.wrap, disabled && { opacity: 0.4 }, pressed && !disabled && { opacity: 0.8 }]}
    >
      <View
        style={[
          styles.disc,
          { width: size, height: size, borderRadius: size / 2 },
          primary ? styles.primary : styles.quiet,
        ]}
      >
        <Glyph name={glyph} color={primary ? colors.onPrimary : colors.ink2} size={primary ? 26 : 20} />
      </View>
      <Text style={[styles.label, primary && styles.labelPrimary]}>{label}</Text>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  wrap: { alignItems: "center", gap: space.xs, minWidth: 80 },
  disc: { alignItems: "center", justifyContent: "center" },
  primary: { backgroundColor: colors.primary },
  quiet: { backgroundColor: colors.surfaceStrong },
  label: { fontFamily: fonts.body, fontSize: 13, color: colors.muted },
  labelPrimary: { color: colors.ink, fontWeight: "500" },
});
