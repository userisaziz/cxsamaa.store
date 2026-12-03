import { StyleSheet, Text, View } from "react-native";
import { colors, fonts, space } from "../theme/tokens";

interface Props {
  steps: string[];
  current: number;
}

/** Three steps as hairline rules: done and current in ink, the rest in the rule colour. */
export function StepIndicator({ steps, current }: Props) {
  return (
    <View style={styles.row} accessibilityLabel={`Step ${current + 1} of ${steps.length}: ${steps[current]}`}>
      {steps.map((label, i) => {
        const reached = i <= current;
        const active = i === current;
        return (
          <View key={label} style={styles.step}>
            <View style={[styles.rule, reached && styles.ruleOn]} />
            <Text style={[styles.label, active && styles.labelActive]}>{label}</Text>
          </View>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  row: { flexDirection: "row", gap: space.sm },
  step: { flex: 1, gap: space.xs },
  rule: { height: 2, backgroundColor: colors.rule },
  ruleOn: { backgroundColor: colors.ink },
  label: { fontSize: 13, fontFamily: fonts.body, color: colors.muted },
  labelActive: { color: colors.ink, fontWeight: "500" },
});
