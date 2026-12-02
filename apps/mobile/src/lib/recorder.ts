/**
 * Guided recording of one enrollment sample as 16 kHz mono 16-bit WAV.
 * Device-only: needs a microphone, so it is type-checked but not run in tests.
 */
import { Audio } from "expo-av";

type RecordingOptions = Audio.RecordingOptions;
import * as FileSystem from "expo-file-system";
import { base64ToBytes } from "./bytes";

export const SAMPLE_SECONDS = 6;

const WAV_16K_MONO: RecordingOptions = {
  isMeteringEnabled: false,
  android: {
    extension: ".wav",
    outputFormat: Audio.AndroidOutputFormat.DEFAULT,
    audioEncoder: Audio.AndroidAudioEncoder.DEFAULT,
    sampleRate: 16000,
    numberOfChannels: 1,
    bitRate: 256000,
  },
  ios: {
    extension: ".wav",
    outputFormat: Audio.IOSOutputFormat.LINEARPCM,
    audioQuality: Audio.IOSAudioQuality.HIGH,
    sampleRate: 16000,
    numberOfChannels: 1,
    bitRate: 256000,
    linearPCMBitDepth: 16,
    linearPCMIsBigEndian: false,
    linearPCMIsFloat: false,
  },
  web: { mimeType: "audio/wav", bitsPerSecond: 256000 },
};

export async function recordSample(): Promise<Uint8Array> {
  const permission = await Audio.requestPermissionsAsync();
  if (!permission.granted) throw new Error("Microphone permission was denied");
  await Audio.setAudioModeAsync({ allowsRecordingIOS: true, playsInSilentModeIOS: true });

  const { recording } = await Audio.Recording.createAsync(WAV_16K_MONO);
  await new Promise((resolve) => setTimeout(resolve, SAMPLE_SECONDS * 1000));
  await recording.stopAndUnloadAsync();
  const uri = recording.getURI();
  if (!uri) throw new Error("Recording produced no file");

  const base64 = await FileSystem.readAsStringAsync(uri, {
    encoding: FileSystem.EncodingType.Base64,
  });
  return base64ToBytes(base64);
}
