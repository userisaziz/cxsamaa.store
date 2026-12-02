import { StatusBar } from "expo-status-bar";
import { useState } from "react";
import { Button, SafeAreaView, ScrollView, Text, TextInput, View } from "react-native";
import { MobileApi, type EnrollmentStatus } from "./lib/api";
import { REQUIRED_SAMPLES, submitEnrollment } from "./lib/enrollment";
import { recordSample, SAMPLE_SECONDS } from "./lib/recorder";
import { fetchFor } from "./lib/transport";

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
      setMessage(`Recording ${SAMPLE_SECONDS} seconds… speak normally`);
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
    <SafeAreaView style={{ flex: 1 }}>
      <StatusBar style="auto" />
      <ScrollView contentContainerStyle={{ padding: 16, gap: 8 }}>
        <Text style={{ fontSize: 20, fontWeight: "600" }}>Voice enrollment</Text>
        <TextInput placeholder="API base URL" value={baseUrl} onChangeText={setBaseUrl} autoCapitalize="none" />
        <TextInput placeholder="Access token" value={token} onChangeText={setToken} secureTextEntry autoCapitalize="none" />
        <TextInput placeholder="Salesperson id" value={salespersonId} onChangeText={setSalespersonId} autoCapitalize="none" />

        <View style={{ gap: 8 }}>
          <Button disabled={busy} title="I agree to voice enrollment" onPress={() => run("Consent", async () => api().grantConsent(salespersonId))} />
          <Button disabled={busy} title="Withdraw consent" color="#b00020" onPress={() => run("Withdraw", async () => { setSamples([]); await api().withdrawConsent(salespersonId); })} />
          <Button disabled={busy} title="Refresh status" onPress={refresh} />
        </View>

        <Text>Samples recorded: {samples.length} of {REQUIRED_SAMPLES}</Text>
        <Button disabled={busy || samples.length >= REQUIRED_SAMPLES} title="Record a sample" onPress={addSample} />
        <Button disabled={busy || samples.length !== REQUIRED_SAMPLES} title="Submit enrollment" onPress={submit} />

        {status && (
          <Text>
            Consent: {status.consent ?? "none"} · Voiceprint: {status.voiceprint_status ?? "not started"}
          </Text>
        )}
        {message !== "" && <Text>{message}</Text>}
      </ScrollView>
    </SafeAreaView>
  );
}
