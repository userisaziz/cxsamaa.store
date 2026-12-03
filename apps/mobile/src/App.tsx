import { StatusBar } from "expo-status-bar";
import { useState } from "react";
import { ScrollView, StyleSheet, Text, TextInput, View } from "react-native";
import { Pill } from "./components/Pill";
import { MobileApi, type EnrollmentStatus } from "./lib/api";
import { REQUIRED_SAMPLES, submitEnrollment } from "./lib/enrollment";
import { recordSample, SAMPLE_SECONDS } from "./lib/recorder";
import { fetchFor } from "./lib/transport";
import { colors, fonts, radius, space } from "./theme/tokens";

// Screens are deliberately small. Recording, chunking and upload live in lib/.
export default function App() {
  const [baseUrl, setBaseUrl] = useState("http://localhost:8000/api/v1");
  const [token, setToken] = useState("");
  const [salespersonId, setSalespersonId] = useState("");
  const [status, setStatus] = useState<EnrollmentStatus | null>(null);
  const [samples, setSamples] = useState<Uint8Array[]>([]);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  const api = () => new MobileApi(baseUrl, token);

  async function run(label: string, fn: () => Promise<unknown>) {
    setBusy(true);
    try {
      await fn();
      setMessage(`${label}: done`);
    } catch (e) {
      setMessage(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  async function refresh() {
    await run("Status", async () => setStatus(await api().status(salespersonId)));
  }

  async function addSample() {
    await run(`Sample ${samples.length + 1}`, async () => {
      setMessage(`Recording ${SAMPLE_SECONDS} seconds. Speak normally.`);
      const bytes = await recordSample();
      setSamples((prev) => [...prev, bytes]);
    });
  }

  async function submit() {
    await run("Enrollment submitted", async () => {
      await submitEnrollment(api(), salespersonId, samples.map((bytes) => ({ bytes })), fetchFor());
      setSamples([]);
      setStatus(await api().status(salespersonId));
    });
  }

  return (
    <View style={styles.screen}>
      <StatusBar style="dark" />
      <ScrollView contentContainerStyle={styles.content}>
        <Text style={styles.eyebrowless}>CXSAMAA</Text>
        <Text style={styles.title}>Voice enrollment</Text>
        <Text style={styles.lede}>
          Enroll your voice once, so the coaching reports can recognise your conversations.
        </Text>

        <View style={styles.card}>
          <Text style={styles.label}>API address</Text>
          <TextInput style={styles.input} value={baseUrl} onChangeText={setBaseUrl} autoCapitalize="none" />
          <Text style={styles.label}>Access token</Text>
          <TextInput style={styles.input} value={token} onChangeText={setToken} secureTextEntry autoCapitalize="none" />
          <Text style={styles.label}>Salesperson id</Text>
          <TextInput style={styles.input} value={salespersonId} onChangeText={setSalespersonId} autoCapitalize="none" />
        </View>

        <View style={styles.stack}>
          <Pill variant="primary" label="I agree to voice enrollment" disabled={busy} onPress={() => run("Consent", async () => api().grantConsent(salespersonId))} />
          <Pill label="Withdraw consent" disabled={busy} onPress={() => run("Withdraw", async () => { setSamples([]); await api().withdrawConsent(salespersonId); })} />
          <Pill label="Refresh status" disabled={busy} onPress={refresh} />
        </View>

        <View style={styles.card}>
          <Text style={styles.body}>
            Samples recorded: {samples.length} of {REQUIRED_SAMPLES}
          </Text>
          <View style={styles.stack}>
            <Pill label="Record a sample" disabled={busy || samples.length >= REQUIRED_SAMPLES} onPress={addSample} />
            <Pill variant="primary" label="Submit enrollment" disabled={busy || samples.length !== REQUIRED_SAMPLES} onPress={submit} />
          </View>
        </View>

        {status && (
          <Text style={styles.body}>
            Consent: {status.consent ?? "none"}. Voiceprint: {status.voiceprint_status ?? "not started"}.
          </Text>
        )}
        {message !== "" && <Text style={styles.note}>{message}</Text>}
      </ScrollView>
    </View>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.canvas },
  content: { padding: space.lg, gap: space.base, paddingTop: space.xl * 2 },
  eyebrowless: { fontSize: 13, fontWeight: "600", color: colors.textMuted, letterSpacing: 0.2 },
  title: { fontFamily: fonts.display, fontSize: 36, fontWeight: "400", color: colors.ink, lineHeight: 40 },
  lede: { fontSize: 16, lineHeight: 24, color: colors.body },
  card: {
    backgroundColor: colors.surfaceCard,
    borderRadius: radius.xl,
    borderWidth: 1,
    borderColor: colors.hairline,
    padding: space.base,
    gap: space.xs,
  },
  label: { fontSize: 14, fontWeight: "500", color: colors.ink, marginTop: space.xs },
  input: {
    minHeight: 44,
    borderRadius: radius.md,
    borderWidth: 1,
    borderColor: colors.hairlineStrong,
    paddingHorizontal: space.base,
    color: colors.ink,
    backgroundColor: colors.surfaceCard,
  },
  stack: { gap: space.sm },
  body: { fontSize: 15, lineHeight: 22, color: colors.body },
  note: { fontSize: 14, color: colors.textMuted },
});
