import { Pressable, StyleSheet, Text, type PressableProps } from "react-native";
import { colors, fonts, radius } from "../theme/tokens";

type Variant = "primary" | "outline";

interface Props extends Omit<PressableProps, "style" | "children"> {
  label: string;
  variant?: Variant;
}

/** ElevenLabs buttons: a near-black ink pill for the primary action, a transparent outline pill for the rest. */
export function Pill({ label, variant = "outline", disabled, ...rest }: Props) {
  const primary = variant === "primary";
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityState={{ disabled: !!disabled }}
      disabled={disabled}
      style={({ pressed }) => [
        styles.base,
        primary ? styles.primary : styles.outline,
        disabled && styles.disabled,
        pressed && !disabled && styles.pressed,
      ]}
      {...rest}
    >
      <Text style={[styles.label, primary ? styles.labelPrimary : styles.labelOutline]}>{label}</Text>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  base: {
    minHeight: 44,
    borderRadius: radius.pill,
    paddingHorizontal: 20,
    alignItems: "center",
    justifyContent: "center",
  },
  primary: { backgroundColor: colors.primary },
  outline: { borderWidth: 1, borderColor: colors.ruleStrong, backgroundColor: "transparent" },
  disabled: { opacity: 0.45 },
  pressed: { opacity: 0.85 },
  label: { fontSize: 16, fontWeight: "500", fontFamily: fonts.body },
  labelPrimary: { color: colors.accentInk },
  labelOutline: { color: colors.ink },
});
