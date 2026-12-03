import { useMemo, useState } from "react";
import { EmptyState, ErrorState, PageHead, Card, CardHead, Skeleton, StatusBadge } from "../components/ui";
import { StageStepper, stageStates } from "../components/StageStepper";
import Runs from "../screens/Runs";
import { useApi } from "../lib/useApi";
import { useTable } from "../lib/table";
import { SortTh } from "../components/TableTools";
import { PipelineDetail } from "../components/PipelineDetail";
import { UploadRecording } from "../components/UploadRecording";

interface ActiveRecording {
  id: string; status: string; uploaded_at: string | null; current_stage: string | null; completed_stages: string[];
  failed_stage: string | null; error_message: string | null; completed_stages_count: number; total_stages: number;
}
interface PipelineState { current_stage: string | null; completed_stages: string[]; failed_stage: string | null; error_message: string | null; retry_count: Record<string, number> }
interface ChunkRow { index: number; file: string | null; start_seconds: number; end_seconds: number; duration_seconds: number; speech_segments: number }
interface ChunkInfo { needs_chunking: boolean; duration_seconds: number; chunks: ChunkRow[] }

const TONE: Record<string, "ok" | "warn" | "bad" | "neutral"> = { COMPLETED: "ok", FAILED: "bad", UPLOADED: "neutral" };

export default function Recordings() {
  const active = useApi<ActiveRecording[]>("/recordings/pipeline/active", 3000);
  const [picked, setPicked] = useState<string | null>(null);
  type LiveCol = "recording" | "status" | "stages" | "current";
  const liveAccessors = useMemo(
    () => ({
      recording: (r: ActiveRecording) => r.id,
      status: (r: ActiveRecording) => r.status,
      stages: (r: ActiveRecording) => r.completed_stages_count,
      current: (r: ActiveRecording) => r.failed_stage ?? r.current_stage ?? "",
    }),
    [],
  );
  const liveTable = useTable<ActiveRecording, LiveCol>(active.data ?? [], liveAccessors, { key: "recording", dir: "asc" });
  const selected = (active.data ?? []).find((r) => r.id === picked) ?? active.data?.[0] ?? null;
  const state = useApi<PipelineState>(selected ? `/recordings/${selected.id}/pipeline-state` : null, 3000);
  const chunks = useApi<ChunkInfo>(selected ? `/recordings/${selected.id}/chunks` : null, 15000);

  type ChunkCol = "part" | "start" | "end" | "length" | "speech";
  const chunkAccessors = useMemo(
    () => ({
      part: (c: ChunkRow) => c.index,
      start: (c: ChunkRow) => c.start_seconds,
      end: (c: ChunkRow) => c.end_seconds,
      length: (c: ChunkRow) => c.duration_seconds,
      speech: (c: ChunkRow) => c.speech_segments,
    }),
    [],
  );
  const chunkTable = useTable<ChunkRow, ChunkCol>(chunks.data?.chunks ?? [], chunkAccessors, { key: "part", dir: "asc" });
  return (
    <>
      <PageHead title="Recordings" sub="Watch processing stage by stage, inspect how each recording was split, and control runs." />
      <Card>
        <CardHead title="Upload a test recording" sub="Choose a salesperson and an audio file. It is processed like a store recording." />
        <UploadRecording onUploaded={(id) => { setPicked(id); active.retry(); }} />
      </Card>
      <div className="grid split-2" style={{ marginTop: 16 }}>
        <Card>
          <CardHead title="Live pipeline" sub="Recordings in progress. Refreshes every three seconds." />
          {active.loading && <Skeleton />}
          {active.error && <ErrorState message={active.error} onRetry={active.retry} />}
          {active.data && active.data.length === 0 && (
            <EmptyState title="Nothing is processing" body="When a run starts, each recording's stages appear here as they complete." />
          )}
          {active.data && active.data.length > 0 && (
            <div className="stack">
              <div className="table-wrap">
                <table className="data">
                  <thead><tr>
                    <SortTh col="recording" label="Recording" sort={liveTable.sort} onSort={liveTable.toggle} />
                    <SortTh col="status" label="Status" sort={liveTable.sort} onSort={liveTable.toggle} />
                    <SortTh col="stages" label="Stages" sort={liveTable.sort} onSort={liveTable.toggle} num />
                    <SortTh col="current" label="Current" sort={liveTable.sort} onSort={liveTable.toggle} />
                  </tr></thead>
                  <tbody>
                    {liveTable.view.map((r) => (
                      <tr key={r.id} aria-selected={selected?.id === r.id} onClick={() => setPicked(r.id)} style={{ cursor: "pointer" }}>
                        <td><button className="row-link">{r.id.slice(0, 8)}</button></td>
                        <td><StatusBadge tone={TONE[r.status] ?? "neutral"}>{r.status.toLowerCase()}</StatusBadge></td>
                        <td className="num">{r.completed_stages_count} of {r.total_stages}</td>
                        <td className="muted">{r.failed_stage ? `Failed at ${r.failed_stage}` : (r.current_stage ?? "Waiting")}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              {selected && (
                <div>
                  <h3 style={{ fontSize: 14, marginBottom: 8 }}>Stages for {selected.id.slice(0, 8)}</h3>
                  {state.error && <ErrorState message={state.error} onRetry={state.retry} />}
                  {state.data && <StageStepper states={stageStates(state.data, selected.status)} />}
                  {(state.data?.error_message || selected.error_message) && (
                    <p role="alert" className="notice notice-danger" style={{ marginTop: 12 }}>{state.data?.error_message ?? selected.error_message}</p>
                  )}
                </div>
              )}
            </div>
          )}
        </Card>

        <Card>
          <CardHead title="Chunks" sub={selected ? `How recording ${selected.id.slice(0, 8)} was split for processing` : "Select a recording in the live pipeline"} />
          {!selected && <EmptyState title="No recording selected" body="Choose a recording to see its chunks." />}
          {selected && chunks.loading && <Skeleton />}
          {selected && chunks.error && <ErrorState message={chunks.error} onRetry={chunks.retry} />}
          {selected && chunks.data && chunks.data.chunks.length === 0 && (
            <EmptyState title="No chunks yet" body="Chunks are created by the preprocessing stage. They appear once it has run." />
          )}
          {selected && chunks.data && chunks.data.chunks.length > 0 && (
            <>
              <p className="muted small" style={{ marginBottom: 8 }}>
                {chunks.data.needs_chunking ? "Split into parts for parallel processing." : "Short recording, processed as one part."} Total {chunks.data.duration_seconds.toFixed(1)} seconds.
              </p>
              <div className="table-wrap">
                <table className="data">
                  <thead><tr>
                    <SortTh col="part" label="Part" sort={chunkTable.sort} onSort={chunkTable.toggle} />
                    <SortTh col="start" label="Start" sort={chunkTable.sort} onSort={chunkTable.toggle} num />
                    <SortTh col="end" label="End" sort={chunkTable.sort} onSort={chunkTable.toggle} num />
                    <SortTh col="length" label="Length" sort={chunkTable.sort} onSort={chunkTable.toggle} num />
                    <SortTh col="speech" label="Speech spans" sort={chunkTable.sort} onSort={chunkTable.toggle} num />
                  </tr></thead>
                  <tbody>
                    {chunkTable.view.map((c) => (
                      <tr key={c.index}>
                        <td>{c.index + 1}</td>
                        <td className="num">{c.start_seconds.toFixed(1)} s</td>
                        <td className="num">{c.end_seconds.toFixed(1)} s</td>
                        <td className="num">{c.duration_seconds.toFixed(1)} s</td>
                        <td className="num">{c.speech_segments}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}
        </Card>
      </div>
      {selected && (
        <div style={{ marginTop: 16 }}>
          <Card>
            <CardHead title="Pipeline detail" sub={`Speakers, transcript and reconciliation for ${selected.id.slice(0, 8)}, from the processed data.`} />
            <PipelineDetail recordingId={selected.id} pollMs={5000} />
          </Card>
        </div>
      )}
      <div style={{ marginTop: 16 }}>
        <Card>
          <CardHead title="Uploads and runs" sub="Start, pause, resume, cancel or rerun a stage." />
          <Runs />
        </Card>
      </div>
    </>
  );
}
