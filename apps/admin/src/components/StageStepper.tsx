import { Check, Circle, CircleAlert, LoaderCircle, Minus } from "lucide-react";

export const STAGES = [
  "preprocess", "stt", "segmentation", "extract-audio", "diarization", "turns", "roles", "analyze", "scoring",
] as const;
export const STAGE_LABEL: Record<string, string> = {
  preprocess: "Preprocess", stt: "Transcribe", segmentation: "Segment", "extract-audio": "Extract clips",
  diarization: "Diarize", turns: "Turns", roles: "Roles", analyze: "Analyse", scoring: "Score",
};

export type StageState = "done" | "running" | "failed" | "waiting" | "skipped";

/** Derive each stage's state from the recording's pipeline_state. */
export function stageStates(state: { completed_stages?: string[]; failed_stage?: string | null }, recordingStatus: string): Record<string, StageState> {
  const done = new Set(state.completed_stages ?? []);
  const finished = recordingStatus === "COMPLETED" || recordingStatus === "FAILED";
  // An uploaded recording has no run in progress yet, so no stage is running.
  const started = !finished && recordingStatus !== "UPLOADED";
  let runningAssigned = false;
  const out: Record<string, StageState> = {};
  for (const s of STAGES) {
    if (done.has(s)) out[s] = "done";
    else if (state.failed_stage === s) out[s] = "failed";
    else if (recordingStatus === "COMPLETED" && s === "diarization") out[s] = "skipped";
    else if (started && !runningAssigned) { out[s] = "running"; runningAssigned = true; }
    else out[s] = "waiting";
  }
  return out;
}

const ICON: Record<StageState, JSX.Element> = {
  done: <Check size={14} aria-hidden="true" />,
  running: <LoaderCircle size={14} className="spin" aria-hidden="true" />,
  failed: <CircleAlert size={14} aria-hidden="true" />,
  waiting: <Circle size={14} aria-hidden="true" />,
  skipped: <Minus size={14} aria-hidden="true" />,
};
const WORD: Record<StageState, string> = { done: "Done", running: "Running", failed: "Failed", waiting: "Waiting", skipped: "Skipped" };

export function StageStepper({ states }: { states: Record<string, StageState> }) {
  return (
    <ol aria-label="Pipeline stages" style={{ listStyle: "none", margin: 0, padding: 0, display: "grid", gap: 8 }}>
      {STAGES.map((s) => (
        <li key={s} className="stage-row" data-state={states[s]} style={{ display: "flex", alignItems: "center", gap: 10 }}>
          <span className={`stage-icon ${states[s]}`}>{ICON[states[s]]}</span>
          <span style={{ flex: 1 }}>{STAGE_LABEL[s]}</span>
          <span className="muted small">{WORD[states[s]]}</span>
        </li>
      ))}
    </ol>
  );
}
