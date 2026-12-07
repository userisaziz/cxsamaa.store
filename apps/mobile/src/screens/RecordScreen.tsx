import { useCallback, useEffect, useRef, useState } from "react";
import { StyleSheet, Text, View } from "react-native";
import { RoundButton } from "../components/RoundButton";
import { Waveform } from "../components/Waveform";
import { ContinuousRecorder, type RecorderState } from "../lib/continuousRecorder";
import { uploadRecording } from "../lib/recordingUpload";
import { UploadQueue, deleteClip, fileQueueStore, persistClip, type PendingUpload } from "../lib/uploadQueue";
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

let sharedQueue: UploadQueue | null = null;
function queue(): UploadQueue {
  sharedQueue ??= new UploadQueue(fileQueueStore());
  return sharedQueue;
}

async function sendQueued(item: PendingUpload): Promise<void> {
  await uploadRecording(item.uri, item.salespersonId, item.mimeType, new Date(item.recordedAt));
  await deleteClip(item.uri);
}

/** How often queued recordings are retried while this screen is open. */
const RETRY_INTERVAL_MS = 60_000;

/**
 * Records a conversation from start to stop, with pause and resume. On stop the
 * clip is saved to a persistent queue first and then uploaded, so a failed
 * upload never loses the recording and never blocks the next one.
 */
export function RecordScreen({ salespersonId, onOpenUploads }: Props) {
  const recorder = useRef(new ContinuousRecorder());
  const [pending, setPending] = useState(0);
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

  const drain = useCallback(async (force = false) => {
    const result = await queue().drain(sendQueued, force);
    setPending(result.remaining);
    return result;
  }, []);

  // Retry anything left from earlier sessions, then keep retrying with backoff.
  useEffect(() => {
    drain().catch(() => undefined);
    const id = setInterval(() => drain().catch(() => undefined), RETRY_INTERVAL_MS);
    return () => clearInterval(id);
  }, [drain]);

  const end = () =>
    run(async () => {
      const startedAt = recorder.current.startedAt();
      const clip = await recorder.current.stop();
      // Save first: from here on the recording survives any network failure.
      const durable = await persistClip(clip.uri).catch(() => clip.uri);
      const entry = await queue().add({
        uri: durable,
        salespersonId,
        mimeType: clip.mimeType,
        recordedAt: startedAt.toISOString(),
      });
      // The recorder is free for the next customer whatever the upload does.
      recorder.current.reset();
      setSeconds(0);
      setMessage("Uploading…");
      await drain(true);
      // Judge by this clip, not the drain totals: an earlier backlog item may
      // have failed while this one went through, or the reverse.
      const waiting = await queue().contains(entry.id);
      setMessage(
        waiting
          ? "Saved on this phone. It will upload automatically when the connection is back."
          : "Uploaded. It is being processed.",
      );
    });

  const retry = () =>
    run(async () => {
      setMessage("Retrying uploads…");
      const result = await drain(true);
      setMessage(
        result.remaining === 0
          ? "All recordings uploaded."
          : `${result.remaining} recording(s) still waiting. They will retry automatically.`,
      );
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

      {pending > 0 && (
        <Text
          style={styles.pending}
          accessibilityRole="button"
          accessibilityLabel={`${pending} recordings waiting to upload. Tap to retry now.`}
          onPress={busy ? undefined : retry}
        >
          {pending} waiting to upload · Tap to retry
        </Text>
      )}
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
  pending: { fontFamily: fonts.body, fontSize: 14, color: colors.ink, textAlign: "center", textDecorationLine: "underline", paddingVertical: space.sm },
});
