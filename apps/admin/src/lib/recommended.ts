/**
 * Suggested choices for a retail store, with the reason shown to the admin.
 * Keys are provider keys from the pipeline catalog. A suggestion is only applied
 * when the catalog says the provider is implemented, so the preset never selects
 * something that cannot run.
 */
export interface Suggestion { key: string; why: string }

export const RECOMMENDED: Record<string, Suggestion[]> = {
  denoise_provider: [{ key: "deepfilternet3", why: "Store floors are noisy: music, trolleys and other talk. Cleaner audio gives better words and speaker separation." }],
  vad_provider: [{ key: "silero_v5", why: "Small and fast. Finds speech on CPU so silence is not transcribed." }],
  segmentation_signal_provider: [{ key: "pyannote_segmentation_3", why: "Pauses and new voices are the clearest sign that one customer has left and another arrived." }],
  diarization_provider: [
    { key: "nemo_sortformer", why: "High accuracy for up to 4 speakers, which covers a salesperson with a small group." },
    { key: "3dspeaker_cam", why: "Fast on a CPU-only server and needs no token." },
  ],
  voiceprint_provider: [{ key: "wespeaker_resnet293", why: "Strong speaker matching for telling the salesperson from customers." }],
};

/** Values the preset sets for speech detection, favouring short replies in noisy rooms. */
export const PRESET_VALUES = { vad_min_speech_duration_ms: 150, vad_speech_pad_ms: 100 } as const;

/** The suggestions for one field, with the first as the main one. */
export const suggestionsFor = (field: string): Suggestion[] => RECOMMENDED[field] ?? [];

/** Why a choice is suggested, or null if it is not. */
export function reasonFor(field: string, key: string): string | null {
  return suggestionsFor(field).find((s) => s.key === key)?.why ?? null;
}

/** Warning for a lightweight choice that suits quiet rooms only. */
export function weakChoiceNote(field: string, key: string): string | null {
  if (field === "denoise_provider" && key === "none") return "Fine for quiet rooms only. For noisy store floors, choose DeepFilterNet3.";
  if (field === "segmentation_signal_provider" && key === "sentence_transformers_multilingual") return "This reads text only and is weak on short sentences. For store audio, pauses and new voices (pyannote segmentation-3.0) are more reliable.";
  return null;
}
