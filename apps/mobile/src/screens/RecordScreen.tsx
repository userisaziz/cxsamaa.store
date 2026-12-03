import { useCallback, useEffect, useRef, useState } from "react";
import { StyleSheet, Text, View } from "react-native";
import { RoundButton } from "../components/RoundButton";
import { Waveform } from "../components/Waveform";
import { ContinuousRecorder, type RecorderState } from "../lib/continuousRecorder";
import { uploadRecording } from "../lib/recordingUpload";
import { colors, fonts, radius, space } from "../theme/tokens";

interface Props {
  salespersonId: string;
  onOpenUploads: () => void;
}

function clock(totalSeconds: number): string {
  const s = Math.floor(totalSeconds);
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  return `${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
}

const LABEL: Record<RecorderState, string> = {
  idle: "Ready to record",
  recording: "Recording…",
  paused: "Paused",
  stopped: "Saved",
};

/** Records a conversation from start to stop, with pause and resume, and uploads it on stop. */
export function RecordScreen({ salespersonId, onOpenUploads }: Props) {
  const recorder = useRef(new ContinuousRecorder());
  const [state, setState] = useState<RecorderState>("idle");
  const [seconds, setSeconds] = useState(0);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  useEffect(() => {
    if (state !== "recording") {
      setSeconds(recorder.current.elapsedSeconds());
      return;
    }
    const id = setInterval(() => setSeconds(recorder.current.elapsedSeconds()), 500);
    return () => clearInterval(id);
  }, [state]);

  const level = useCallback(() => recorder.current.level(), []);

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setMessage(null);
    try {
      await action();
    } catch (e) {
      setMessage(e instanceof Error ? e.message : "Something went wrong.");
    } finally {
      setBusy(false);
      setState(recorder.current.getState());
    }
  }

  const end = () =>
    run(async () => {
      const startedAt = new Date(Date.now() - recorder.current.elapsedSeconds() * 1000);
      const clip = await recorder.current.stop();
      setMessage("Uploading…");
      await uploadRecording(clip.uri, salespersonId, clip.mimeType, startedAt);
      setMessage("Uploaded. It is being processed.");
      recorder.current.reset();
      setSeconds(0);
    });

  const idle = state === "idle" || state === "stopped";
  const main =
    idle
      ? { glyph: "record" as const, label: "Record", onPress: () => run(() => recorder.current.start()) }
      : state === "recording"
        ? { glyph: "pause" as const, label: "Pause", onPress: () => run(() => recorder.current.pause()) }
        : { glyph: "record" as const, label: "Resume", onPress: () => run(() => recorder.current.resume()) };

  return (
    <View style={styles.screen} accessibilityLabel="Record a conversation">
      <View style={styles.readout} accessibilityLiveRegion="polite">
        <Text style={styles.timer}>{clock(seconds)}</Text>
        <Text style={styles.status}>{LABEL[state]}</Text>
      </View>

      <Waveform active={state === "recording"} level={level} />

      <View style={styles.controls}>
        <RoundButton glyph="stop" label="End" disabled={busy || idle} onPress={end} />
        <RoundButton glyph={main.glyph} label={main.label} primary disabled={busy} onPress={main.onPress} />
        <RoundButton glyph="list" label="Uploads" onPress={onOpenUploads} />
      </View>

      <Text style={styles.message} accessibilityRole={message ? "alert" : undefined}>
        {message ?? (idle ? "Start when the customer arrives. End uploads the recording." : " ")}
      </Text>
    </View>
  );
}

const styles = StyleSheet.create({
  screen: {
    gap: space.xl,
    paddingVertical: space.xl,
    paddingHorizontal: space.lg,
    borderRadius: radius.xl,
    backgroundColor: colors.panel,
    borderWidth: 1,
    borderColor: colors.rule,
  },
  readout: { alignItems: "center", gap: space.xs, paddingTop: space.lg },
  timer: { fontFamily: fonts.display, fontWeight: "300", fontSize: 56, color: colors.ink, fontVariant: ["tabular-nums"] },
  status: { fontFamily: fonts.body, fontSize: 14, color: colors.muted },
  controls: { flexDirection: "row", alignItems: "flex-start", justifyContent: "space-between", paddingHorizontal: space.sm },
  message: { fontFamily: fonts.body, fontSize: 14, color: colors.muted, textAlign: "center", minHeight: 20 },
});
