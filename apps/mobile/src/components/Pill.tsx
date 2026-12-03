import { Pressable, StyleSheet, Text, type PressableProps } from "react-native";
import { colors, fonts, radius } from "../theme/tokens";

type Variant = "primary" | "outline";

interface Props extends Omit<PressableProps, "style" | "children"> {
  label: string;
  variant?: Variant;
}

/** The brand button: an ink pill for the primary action, a hairline outline for the rest. */
export function Pill({ label, variant = "outline", disabled, ...rest }: Props) {
  const primary = variant === "primary";
  return (
    <Pressable
      accessibilityRole="button"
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
  primary: { backgroundColor: colors.primaryPill },
  outline: { borderWidth: 1, borderColor: colors.hairlineStrong, backgroundColor: "transparent" },
  disabled: { opacity: 0.4 },
  pressed: { opacity: 0.85 },
  label: { fontSize: 15, fontWeight: "500", fontFamily: fonts.body },
  labelPrimary: { color: colors.onPrimary },
  labelOutline: { color: colors.ink },
});
