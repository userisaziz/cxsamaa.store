import { StatusBar } from "expo-status-bar";
import { useEffect, useMemo, useState } from "react";
import { ScrollView, StyleSheet, Text, TextInput, View } from "react-native";
import { Pill } from "./components/Pill";
import { TabBar, type Tab } from "./components/TabBar";
import { Glyph } from "./components/Glyph";
import { StepIndicator } from "./components/StepIndicator";
import { RecordScreen } from "./screens/RecordScreen";
import { UploadsScreen } from "./screens/UploadsScreen";
import { MobileApi, type EnrollmentStatus } from "./lib/api";
import { REQUIRED_SAMPLES, submitEnrollment } from "./lib/enrollment";
import { recordSample, SAMPLE_SECONDS } from "./lib/recorder";
import {
  API_BASE_URL,
  restoreAccount,
  signIn,
  signOut,
  SignInError,
  tokenSource,
  type Account,
} from "./lib/session";
import { fetchFor } from "./lib/transport";
import { colors, fonts, radius, space } from "./theme/tokens";

type Section = "profile" | "record" | "uploads";
const TABS: Tab<Section>[] = [
  { key: "record", label: "Record", glyph: "mic" },
  { key: "uploads", label: "Uploads", glyph: "list" },
  { key: "profile", label: "Profile", glyph: "person" },
];
const STEPS = ["Consent", "Record", "Done"];
const FRIENDLY_ERROR = "Something went wrong. Check your connection and try again.";

type Phase = "booting" | "signed-out" | "consent" | "record" | "processing" | "done";

/** Works out which screen to show from the server's view of the enrolment. */
function phaseFor(status: EnrollmentStatus | null, submitted: boolean): Phase {
  if (!status) return "booting";
  if (status.voiceprint_status === "enrolled") return "done";
  if (status.consent !== "granted") return "consent";
  if (submitted || status.voiceprint_status === "pending" || status.voiceprint_status === "processing") {
    return "processing";
  }
  return "record";
}

export default function App() {
  const api = useMemo(() => new MobileApi(API_BASE_URL, tokenSource), []);

  const [booting, setBooting] = useState(true);
  const [account, setAccount] = useState<Account | null>(null);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [status, setStatus] = useState<EnrollmentStatus | null>(null);
  const [samples, setSamples] = useState<Uint8Array[]>([]);
  const [submitted, setSubmitted] = useState(false);
  const [recording, setRecording] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const phase: Phase = booting ? "booting" : !account ? "signed-out" : phaseFor(status, submitted);
  const stepIndex = phase === "consent" ? 0 : phase === "record" || phase === "processing" ? 1 : 2;
  const firstName = account?.fullName.split(" ")[0] ?? "";

  async function attempt(fn: () => Promise<void>) {
    setBusy(true);
    setError("");
    try {
      await fn();
    } catch (e) {
      console.warn("enrollment request failed", e);
      if (e instanceof SignInError) {
        setError(e.message);
        // The stored session has gone (expired or removed): show the sign-in form again.
        if ((await restoreAccount()) === null) {
          setAccount(null);
          setStatus(null);
        }
      } else {
        setError(FRIENDLY_ERROR);
      }
    } finally {
      setBusy(false);
    }
  }

  async function loadStatus(salespersonId: string) {
    setStatus(await api.status(salespersonId));
  }

  useEffect(() => {
    void (async () => {
      const saved = await restoreAccount();
      setBooting(false);
      if (saved) {
        setAccount(saved);
        await attempt(() => loadStatus(saved.salespersonId));
      }
    })();
    // Runs once at start-up; later changes come from the actions below.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function submitSignIn() {
    await attempt(async () => {
      const signedIn = await signIn(email, password);
      setPassword("");
      setAccount(signedIn);
      await loadStatus(signedIn.salespersonId);
    });
  }

  async function logOut() {
    await signOut();
    setAccount(null);
    setStatus(null);
    setSamples([]);
    setSubmitted(false);
    setPassword("");
    setError("");
  }

  async function refresh() {
    if (account) await attempt(() => loadStatus(account.salespersonId));
  }

  async function agree() {
    if (account) await attempt(async () => setStatus(await api.grantConsent(account.salespersonId)));
  }

  async function withdraw() {
    if (!account) return;
    await attempt(async () => {
      setSamples([]);
      setSubmitted(false);
      setStatus(await api.withdrawConsent(account.salespersonId));
    });
  }

  async function record() {
    await attempt(async () => {
      setRecording(true);
      try {
        const bytes = await recordSample();
        setSamples((prev) => [...prev, bytes]);
      } finally {
        setRecording(false);
      }
    });
  }

  async function finish() {
    if (!account) return;
    await attempt(async () => {
      await submitEnrollment(api, account.salespersonId, samples.map((bytes) => ({ bytes })), fetchFor());
      setSamples([]);
      setSubmitted(true);
      await loadStatus(account.salespersonId);
    });
  }

  const inFlow = account && phase !== "signed-out" && phase !== "booting";
  const [section, setSection] = useState<Section>("record");

  return (
    <View style={styles.screen}>
      <StatusBar style="dark" />
      <ScrollView contentContainerStyle={styles.content} keyboardShouldPersistTaps="handled">
        <View style={styles.column}>
          <View style={styles.topRow}>
            <Text style={styles.wordmark}>Samaa</Text>
          </View>

          {phase === "booting" && <Text style={styles.body}>Loading…</Text>}

          {phase === "signed-out" && (
            <View style={styles.panel}>
              <View style={styles.logo}><Glyph name="record" color={colors.onPrimary} size={28} /></View>
              <Text style={styles.heading}>Sign in</Text>
              <Text style={styles.body}>Use the email and password from your sales account.</Text>
              <TextInput
                style={styles.input}
                placeholder="Email"
                placeholderTextColor={colors.muted}
                value={email}
                onChangeText={setEmail}
                autoCapitalize="none"
                autoComplete="email"
                keyboardType="email-address"
                textContentType="emailAddress"
                editable={!busy}
              />
              <TextInput
                style={styles.input}
                placeholder="Password"
                placeholderTextColor={colors.muted}
                value={password}
                onChangeText={setPassword}
                secureTextEntry
                autoComplete="password"
                textContentType="password"
                editable={!busy}
                onSubmitEditing={submitSignIn}
              />
              <Pill
                variant="primary"
                label={busy ? "Signing in…" : "Sign in"}
                disabled={busy || email.trim() === "" || password === ""}
                onPress={submitSignIn}
              />
            </View>
          )}

          {account && section === "profile" && (
            <View style={styles.section} accessibilityLabel="Profile">
            <View style={styles.panel}>
              <View style={styles.identity}>
                <View style={styles.avatar}>
                  <Text style={styles.initials}>{account.fullName.split(" ").map((w) => w[0]).slice(0, 2).join("").toUpperCase()}</Text>
                </View>
                <View style={{ flex: 1 }}>
                  <Text style={styles.name}>{account.fullName}</Text>
                  <Text style={styles.body}>{account.email}</Text>
                </View>
              </View>
              <Pill label="Sign out" disabled={busy} onPress={logOut} />
            </View>
            {inFlow && (
            <>
              <Text style={styles.greeting}>Hi {firstName}</Text>
              <StepIndicator steps={STEPS} current={stepIndex} />
            </>
          )}

            {phase === "consent" && (
            <View style={styles.panel}>
              <Text style={styles.heading}>Enrol your voice</Text>
              <Text style={styles.body}>
                We use a short voice profile so your coaching reports can tell your conversations apart from
                your customers'.
              </Text>
              <View style={styles.ruled}>
                <Text style={styles.ruledRow}>
                  You record {REQUIRED_SAMPLES} short samples, about {SAMPLE_SECONDS} seconds each.
                </Text>
                <Text style={styles.ruledRow}>Only your voice profile is kept. You can withdraw at any time.</Text>
              </View>
              <Pill variant="primary" label="I agree" disabled={busy} onPress={agree} />
            </View>
          )}

            {phase === "record" && (
            <View style={styles.panel}>
              <Text style={styles.heading}>Record your voice</Text>
              <View style={styles.reading}>
                <Text style={styles.readingValue} accessibilityLabel={`${samples.length} of ${REQUIRED_SAMPLES} samples recorded`}>
                  {samples.length}/{REQUIRED_SAMPLES}
                </Text>
                <Text style={styles.readingUnit}>samples recorded</Text>
              </View>
              <SampleSegments done={samples.length} total={REQUIRED_SAMPLES} />
              <Text style={styles.body}>
                Find a quiet spot. When you tap record, speak naturally for {SAMPLE_SECONDS} seconds.
              </Text>
              {samples.length < REQUIRED_SAMPLES ? (
                <Pill
                  variant="primary"
                  label={recording ? "Recording…" : "Record sample"}
                  disabled={busy || recording}
                  onPress={record}
                />
              ) : (
                <Pill variant="primary" label="Finish enrolment" disabled={busy} onPress={finish} />
              )}
            </View>
          )}

            {phase === "processing" && (
            <View style={styles.panel}>
              <Text style={styles.heading}>Almost there</Text>
              <Text style={styles.body}>
                We're building your voice profile. This usually takes a few minutes. You don't need to stay on
                this screen.
              </Text>
              <Pill label="Check again" disabled={busy} onPress={refresh} />
            </View>
          )}

            {phase === "done" && (
            <View style={styles.panel}>
              <Text style={styles.heading}>You're enrolled</Text>
              <Text style={styles.body}>Your coaching reports will now recognise your conversations.</Text>
              <Pill label="Withdraw my voice profile" disabled={busy} onPress={withdraw} />
            </View>
          )}

            {error !== "" && <Text style={styles.error}>{error}</Text>}
            </View>
          )}

          {account && section === "record" && <RecordScreen salespersonId={account.salespersonId} onOpenUploads={() => setSection("uploads")} />}
          {account && section === "uploads" && <UploadsScreen api={api} salespersonId={account.salespersonId} />}
        </View>
      </ScrollView>
      {account && <TabBar tabs={TABS} current={section} onChange={setSection} />}
    </View>
  );
}

/** Five rules: recorded samples in ink, the next one in amber. */
function SampleSegments({ done, total }: { done: number; total: number }) {
  return (
    <View style={styles.segments}>
      {Array.from({ length: total }, (_, i) => (
        <View key={i} style={[styles.segment, i < done && styles.segmentDone, i === done && styles.segmentNext]} />
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  switch: { flexDirection: "row", flexWrap: "wrap", gap: space.sm },
  section: { gap: space.md },
  identity: { flexDirection: "row", alignItems: "center", gap: space.base },
  avatar: { width: 56, height: 56, borderRadius: 28, backgroundColor: colors.surfaceStrong, alignItems: "center", justifyContent: "center" },
  initials: { fontFamily: fonts.display, fontSize: 20, color: colors.ink },
  name: { fontFamily: fonts.display, fontSize: 22, color: colors.ink },
  logo: { width: 56, height: 56, borderRadius: 28, backgroundColor: colors.primary, alignItems: "center", justifyContent: "center" },
  screen: { flex: 1, backgroundColor: colors.canvas },
  content: { padding: space.lg, paddingTop: space.xl * 2, paddingBottom: space.xl, alignItems: "center", flexGrow: 1 },
  column: { width: "100%", maxWidth: 440, gap: space.lg },
  topRow: { flexDirection: "row", alignItems: "center", justifyContent: "space-between" },
  wordmark: { fontSize: 15, fontWeight: "500", fontFamily: fonts.display, color: colors.ink, letterSpacing: 0.3 },
  greeting: { fontSize: 26, fontWeight: "500", fontFamily: fonts.display, color: colors.ink },
  panel: {
    backgroundColor: colors.panel,
    borderRadius: radius.xl,
    borderWidth: 1,
    borderColor: colors.rule,
    padding: space.lg,
    gap: space.base,
  },
  heading: { fontSize: 24, fontWeight: "500", fontFamily: fonts.display, color: colors.ink },
  body: { fontSize: 16, lineHeight: 24, fontFamily: fonts.body, color: colors.muted },
  input: {
    minHeight: 48,
    borderRadius: radius.md,
    borderWidth: 1,
    borderColor: colors.ruleStrong,
    paddingHorizontal: space.base,
    fontSize: 16,
    fontFamily: fonts.body,
    color: colors.ink,
    backgroundColor: colors.panel,
  },
  ruled: { borderTopWidth: 1, borderTopColor: colors.rule },
  ruledRow: {
    paddingVertical: space.sm,
    borderBottomWidth: 1,
    borderBottomColor: colors.rule,
    fontSize: 15,
    lineHeight: 22,
    fontFamily: fonts.body,
    color: colors.ink2,
  },
  reading: { gap: space.xs },
  readingValue: { fontSize: 56, lineHeight: 60, fontFamily: fonts.measured, color: colors.ink, fontVariant: ["tabular-nums"] },
  readingUnit: { fontSize: 14, fontFamily: fonts.body, color: colors.muted },
  segments: { flexDirection: "row", gap: space.xs },
  segment: { flex: 1, height: 6, borderRadius: 2, backgroundColor: colors.rule },
  segmentDone: { backgroundColor: colors.ink },
  segmentNext: { backgroundColor: colors.mutedSoft },
  error: { fontSize: 14, lineHeight: 20, fontFamily: fonts.body, color: colors.bad },
});
