/**
 * Continuous recording of a conversation, with start, pause, resume and stop.
 * Uses expo-av's Recording, which can pause and resume on iOS and Android.
 * Device-only: needs a microphone, so it is type-checked, not run in tests.
 *
 * In the background (screen off or app in the background) Android needs a
 * foreground service. That is a native change and is not included here.
 */
import { Audio } from "expo-av";

export type RecorderState = "idle" | "recording" | "paused" | "stopped";

const OPTIONS: Audio.RecordingOptions = {
  isMeteringEnabled: true,
  android: {
    extension: ".m4a",
    outputFormat: Audio.AndroidOutputFormat.MPEG_4,
    audioEncoder: Audio.AndroidAudioEncoder.AAC,
    sampleRate: 16000,
    numberOfChannels: 1,
    bitRate: 64000,
  },
  ios: {
    extension: ".m4a",
    outputFormat: Audio.IOSOutputFormat.MPEG4AAC,
    audioQuality: Audio.IOSAudioQuality.MEDIUM,
    sampleRate: 16000,
    numberOfChannels: 1,
    bitRate: 64000,
    linearPCMBitDepth: 16,
    linearPCMIsBigEndian: false,
    linearPCMIsFloat: false,
  },
  web: { mimeType: "audio/webm", bitsPerSecond: 64000 },
};

export class ContinuousRecorder {
  private recording: Audio.Recording | null = null;
  private state: RecorderState = "idle";
  private elapsedBeforePause = 0;
  private segmentStarted = 0;
  private startedAtMs = 0;

  getState(): RecorderState {
    return this.state;
  }

  /** Seconds of audio captured so far, not counting paused time. */
  elapsedSeconds(): number {
    const running = this.state === "recording" ? (Date.now() - this.segmentStarted) / 1000 : 0;
    return this.elapsedBeforePause + running;
  }

  /** Current input loudness from 0 (silence) to 1, from the recorder's metering. */
  async level(): Promise<number> {
    if (this.state !== "recording" || !this.recording) return 0;
    const st = await this.recording.getStatusAsync();
    const db = st.isRecording ? (st.metering ?? -160) : -160;
    return Math.min(1, Math.max(0, (db + 60) / 60));
  }

  async start(): Promise<void> {
    if (this.state !== "idle") throw new Error("A recording is already in progress");
    const permission = await Audio.requestPermissionsAsync();
    if (!permission.granted) throw new Error("Microphone permission was denied");
    await Audio.setAudioModeAsync({ allowsRecordingIOS: true, playsInSilentModeIOS: true, staysActiveInBackground: true });
    const { recording } = await Audio.Recording.createAsync(OPTIONS);
    this.recording = recording;
    this.elapsedBeforePause = 0;
    this.segmentStarted = Date.now();
    this.startedAtMs = this.segmentStarted;
    this.state = "recording";
  }

  /** Wall-clock time the recording started (pauses do not move it). */
  startedAt(): Date {
    return new Date(this.startedAtMs || Date.now());
  }

  async pause(): Promise<void> {
    if (this.state !== "recording" || !this.recording) return;
    await this.recording.pauseAsync();
    this.elapsedBeforePause = this.elapsedSeconds();
    this.state = "paused";
  }

  async resume(): Promise<void> {
    if (this.state !== "paused" || !this.recording) return;
    await this.recording.startAsync();
    this.segmentStarted = Date.now();
    this.state = "recording";
  }

  /** Ends the recording and returns the local file URI, ready to upload. */
  async stop(): Promise<{ uri: string; seconds: number; mimeType: string }> {
    if ((this.state !== "recording" && this.state !== "paused") || !this.recording) {
      throw new Error("Nothing is being recorded");
    }
    const seconds = this.elapsedSeconds();
    await this.recording.stopAndUnloadAsync();
    const uri = this.recording.getURI();
    this.recording = null;
    this.state = "stopped";
    if (!uri) throw new Error("Recording produced no file");
    return { uri, seconds, mimeType: "audio/mp4" };
  }

  /** Returns to idle so a new recording can start. */
  reset(): void {
    this.recording = null;
    this.elapsedBeforePause = 0;
    this.state = "idle";
  }
}
