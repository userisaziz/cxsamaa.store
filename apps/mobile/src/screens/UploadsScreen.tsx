import { useCallback, useEffect, useState } from "react";
import { StyleSheet, Text, View } from "react-native";
import { Glyph } from "../components/Glyph";
import { Pill } from "../components/Pill";
import type { MobileApi, RecordingItem } from "../lib/api";
import { describeStatus, formatDuration } from "../lib/recordingStatus";
import { colors, fonts, radius, space } from "../theme/tokens";

interface Props {
  api: MobileApi;
  salespersonId: string;
}

/** The salesperson's own uploaded recordings and where each one is in processing. */
export function UploadsScreen({ api, salespersonId }: Props) {
  const [items, setItems] = useState<RecordingItem[] | null>(null);
  const [error, setError] = useState(false);
  const [loading, setLoading] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(false);
    try {
      setItems((await api.recordings(salespersonId)).items);
    } catch {
      setError(true);
    } finally {
      setLoading(false);
    }
  }, [api, salespersonId]);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <View style={styles.panel} accessibilityLabel="My uploads">
      <View style={styles.head}>
        <Text style={styles.heading}>Uploads</Text>
        <Pill label={loading ? "Refreshing…" : "Refresh"} disabled={loading} onPress={load} />
      </View>
      {error && <Text style={styles.error}>Could not load your uploads. Check your connection and try again.</Text>}
      {items && items.length === 0 && <Text style={styles.body}>Nothing uploaded yet. Recordings you make appear here.</Text>}
      {items?.map((r) => {
        const st = describeStatus(r.status);
        const d = new Date(r.recorded_at ?? r.uploaded_at);
        const length = formatDuration(r.duration_seconds);
        return (
          <View key={r.id} style={styles.row}>
            <View style={[styles.mark, st.tone === "problem" && styles.markBad]}>
              <Glyph name={st.tone === "problem" ? "stop" : "mic"} color={st.tone === "problem" ? colors.bad : colors.ink2} size={18} />
            </View>
            <View style={styles.rowText}>
              <Text style={styles.when}>{d.toLocaleDateString(undefined, { day: "numeric", month: "short" })}, {d.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" })}</Text>
              <Text style={styles.meta}>
                {length !== "" ? `${length} long` : "Length pending"}
                {st.tone === "problem" ? ". Tell your manager." : ""}
              </Text>
            </View>
            <Text style={[styles.status, st.tone === "problem" && styles.problem]}>{st.label}</Text>
          </View>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  panel: { gap: space.xs, padding: space.lg, borderRadius: radius.xl, borderWidth: 1, borderColor: colors.rule, backgroundColor: colors.panel },
  head: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", marginBottom: space.sm },
  heading: { fontFamily: fonts.display, fontWeight: "300", fontSize: 28, color: colors.ink },
  body: { fontFamily: fonts.body, fontSize: 15, color: colors.muted, lineHeight: 22 },
  row: { flexDirection: "row", alignItems: "center", gap: space.sm, paddingVertical: space.sm, borderTopWidth: 1, borderTopColor: colors.rule },
  mark: { width: 40, height: 40, borderRadius: 20, backgroundColor: colors.surfaceStrong, alignItems: "center", justifyContent: "center" },
  markBad: { backgroundColor: "#fee2e2" },
  rowText: { flex: 1, gap: 2 },
  when: { fontFamily: fonts.body, fontSize: 15, color: colors.ink },
  status: { fontFamily: fonts.body, fontSize: 13, color: colors.muted },
  problem: { color: colors.bad },
  meta: { fontFamily: fonts.body, fontSize: 13, color: colors.muted },
  error: { fontFamily: fonts.body, fontSize: 14, color: colors.bad },
});
