import { ArrowLeft, Pause, Play } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { api, apiBlobUrl, errorText } from "../api/client";
import { Waveform } from "../components/Waveform";
import { Card, CardHead, EmptyState, ErrorState, Loading, PageHead, Skeleton, StatusBadge } from "../components/ui";
import { useApi } from "../lib/useApi";
import { useTable } from "../lib/table";
import { NoMatches, SortTh, TableSearch } from "../components/TableTools";

interface ConversationItem {
  id: string; recording_id: string; salesperson_id: string | null; start_time: number; end_time: number;
  duration_seconds: number | null; segment_count: number; summary: string | null; recorded_at: string | null;
  outcome: string | null; confidence: number | null; intent: string | null;
}
interface ConversationPage { items: ConversationItem[]; total: number; page: number; total_pages: number }
interface Analysis {
  intent: string | null; customer_expectation: string | null; products: string[] | null; budget: string | null;
  objections: unknown[] | null; competitors: string[] | null; closing_attempt: boolean; outcome: string | null;
  confidence: number | null; summary: string | null;
}
interface Segment { id: string; speaker_label: string; role_label: string | null; start_time: number; end_time: number; text: string }
interface Waveform { duration_seconds: number; bins: number; peaks: number[] }

const fmt = (t: number) => {
  const m = Math.floor(t / 60), s = Math.floor(t % 60);
  return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
};

export function InteractionsList({ onOpen }: { onOpen: (id: string) => void }) {
  const [page, setPage] = useState(1);
  const list = useApi<ConversationPage>(`/conversations?page=${page}&page_size=25`);
  type IxCol = "id" | "recorded" | "length" | "segments" | "intent" | "outcome";
  const accessors = useMemo(
    () => ({
      id: (i: ConversationItem) => i.id,
      recorded: (i: ConversationItem) => i.recorded_at ?? "",
      length: (i: ConversationItem) => i.duration_seconds ?? Math.max(0, i.end_time - i.start_time),
      segments: (i: ConversationItem) => i.segment_count,
      intent: (i: ConversationItem) => i.intent ?? "",
      outcome: (i: ConversationItem) => i.outcome ?? "",
    }),
    [],
  );
  const table = useTable<ConversationItem, IxCol>(list.data?.items ?? [], accessors, { key: "recorded", dir: "desc" });
  const rows = table.view;

  return (
    <>
      <PageHead title="Interactions" sub="Customer conversations found in processed recordings, after segmentation." />
      <Card>
        <CardHead
          title="All interactions"
          sub={list.data ? `${list.data.total} in total` : "Loading"}
        />
        {list.loading && <Skeleton />}
        {list.error && <ErrorState message={list.error} onRetry={list.retry} />}
        {list.data && list.data.total === 0 && (
          <EmptyState title="No interactions yet" body="Interactions appear here once a recording has finished processing. Upload a recording from Recordings and start a run." />
        )}
        {list.data && list.data.items.length > 0 && (
          <TableSearch value={table.query} onChange={table.setQuery} label="Search intent or outcome" shown={table.shown} total={table.total} />
        )}
        {list.data && list.data.items.length > 0 && rows.length === 0 && <NoMatches onClear={() => table.setQuery("")} />}
        {rows.length > 0 && (
          <div className="table-wrap">
            <table className="data">
              <thead><tr>
                <SortTh col="id" label="Interaction" sort={table.sort} onSort={table.toggle} />
                <SortTh col="recorded" label="Recorded" sort={table.sort} onSort={table.toggle} />
                <SortTh col="length" label="Length" sort={table.sort} onSort={table.toggle} num />
                <SortTh col="segments" label="Segments" sort={table.sort} onSort={table.toggle} num />
                <SortTh col="intent" label="Intent (model)" sort={table.sort} onSort={table.toggle} />
                <SortTh col="outcome" label="Outcome (model)" sort={table.sort} onSort={table.toggle} />
              </tr></thead>
              <tbody>
                {rows.map((i) => (
                  <tr key={i.id}>
                    <td><button className="row-link" onClick={() => onOpen(i.id)}>{i.id.slice(0, 8)}</button></td>
                    <td className="muted">{i.recorded_at ? new Date(i.recorded_at).toLocaleString("en-IN") : "Not recorded"}</td>
                    <td className="num">{fmt(i.duration_seconds ?? Math.max(0, i.end_time - i.start_time))}</td>
                    <td className="num">{i.segment_count}</td>
                    <td>{i.intent ?? "Not analysed"}</td>
                    <td>{i.outcome ? <StatusBadge tone="neutral">{i.outcome}</StatusBadge> : <span className="muted">Not analysed</span>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {list.data && list.data.total_pages > 1 && (
          <div className="row" style={{ justifyContent: "flex-end", marginTop: 12 }}>
            <button className="btn sm" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>Previous</button>
            <span className="muted small">Page {page} of {list.data.total_pages}</span>
            <button className="btn sm" disabled={page >= list.data.total_pages} onClick={() => setPage((p) => p + 1)}>Next</button>
          </div>
        )}
      </Card>
    </>
  );
}

export function InteractionDetail({ id, onBack }: { id: string; onBack: () => void }) {
  const conv = useApi<ConversationItem>(`/conversations/${id}`);
  const analysis = useApi<Analysis>(`/conversations/${id}/analysis`);
  const rec = conv.data?.recording_id ?? null;
  const transcript = useApi<Segment[]>(rec ? `/recordings/${rec}/transcript` : null);
  const wave = useApi<Waveform>(rec ? `/recordings/${rec}/waveform?bins=600` : null);
  const [audioUrl, setAudioUrl] = useState<string | null>(null);
  const [audioError, setAudioError] = useState<string | null>(null);
  const [playing, setPlaying] = useState(false);
  const [time, setTime] = useState(0);
  const audioRef = useRef<HTMLAudioElement>(null);

  useEffect(() => {
    if (!rec) return;
    let url: string | null = null;
    let alive = true;
    apiBlobUrl(`/recordings/${rec}/audio`)
      .then((u) => { url = u; if (alive) setAudioUrl(u); else URL.revokeObjectURL(u); })
      .catch((e) => alive && setAudioError(errorText(e)));
    return () => { alive = false; if (url) URL.revokeObjectURL(url); };
  }, [rec]);

  const total = wave.data?.duration_seconds ?? conv.data?.end_time ?? 0;
  const segs = (transcript.data ?? []).filter((s) => conv.data && s.end_time > conv.data.start_time && s.start_time < conv.data.end_time);
  const active = segs.findIndex((s) => time >= s.start_time && time < s.end_time);

  function seek(seconds: number) {
    if (audioRef.current) audioRef.current.currentTime = seconds;
    setTime(seconds);
  }

  if (conv.loading) return <Loading />;
  if (conv.error) return <ErrorState message={conv.error} onRetry={conv.retry} />;
  if (!conv.data) return null;
  const c = conv.data;

  return (
    <>
      <button className="btn sm" onClick={onBack} style={{ marginBottom: 12 }}><ArrowLeft size={14} aria-hidden="true" /> All interactions</button>
      <PageHead
        title={`Interaction ${c.id.slice(0, 8)}`}
        sub={`${c.recorded_at ? new Date(c.recorded_at).toLocaleString("en-IN") : "Recording time not recorded"} · ${fmt(c.start_time)} to ${fmt(c.end_time)} in the recording`}
        actions={c.outcome ? <StatusBadge tone="neutral">Outcome (model): {c.outcome}</StatusBadge> : undefined}
      />
      <div className="grid split-2">
        <div className="grid" style={{ gap: 16 }}>
          <Card>
            <CardHead title="Audio and waveform" sub="The full recording. The highlighted part is this interaction." />
            {audioError && <ErrorState message={audioError} />}
            {!audioError && !audioUrl && <Skeleton lines={2} />}
            {audioUrl && (
              <audio
                ref={audioRef}
                src={audioUrl}
                preload="metadata"
                onTimeUpdate={(e) => setTime(e.currentTarget.currentTime)}
                onPlay={() => setPlaying(true)}
                onPause={() => setPlaying(false)}
                onEnded={() => setPlaying(false)}
                style={{ display: "none" }}
              />
            )}
            {wave.loading && <Skeleton lines={2} />}
            {wave.error && <ErrorState message={wave.error} onRetry={wave.retry} />}
            {wave.data && (
              <>
                <Waveform
                  peaks={wave.data.peaks}
                  progress={total ? time / total : 0}
                  rangeStart={total ? c.start_time / total : undefined}
                  rangeEnd={total ? c.end_time / total : undefined}
                  onSeek={(f) => seek(f * total)}
                  label="Seek within the recording"
                />
                <div className="audio" style={{ marginTop: 12 }}>
                  <button className="play" aria-label={playing ? "Pause" : "Play"} disabled={!audioUrl} onClick={() => (playing ? audioRef.current?.pause() : audioRef.current?.play())}>
                    {playing ? <Pause size={16} /> : <Play size={16} />}
                  </button>
                  <button className="btn sm" disabled={!audioUrl} onClick={() => seek(c.start_time)}>Go to interaction start</button>
                  <span className="tabular small muted">{fmt(time)} / {fmt(total)}</span>
                </div>
              </>
            )}
          </Card>
          <Card>
            <CardHead title="Transcript" sub="Speaker labels and timestamps. Select a line to seek." />
            {transcript.loading && <Skeleton />}
            {transcript.error && <ErrorState message={transcript.error} onRetry={transcript.retry} />}
            {transcript.data && segs.length === 0 && <EmptyState title="No transcript for this interaction" body="The transcription stage has not produced text for this part of the recording." />}
            <div role="list" aria-label="Transcript">
              {segs.map((s, i) => (
                <div role="listitem" key={s.id}>
                  <button className="transcript-row" aria-current={i === active ? "true" : undefined} onClick={() => seek(s.start_time)}>
                    <span className="ts">{fmt(s.start_time)}</span>
                    <span className="speaker">{s.role_label ?? s.speaker_label}</span>
                    <span>{s.text}</span>
                  </button>
                </div>
              ))}
            </div>
          </Card>
        </div>
        <Card>
          <CardHead title="Analysis" sub="Model output. Treat it as interpretation until a person has checked it." />
          {analysis.loading && <Skeleton />}
          {analysis.error && <EmptyState title="Not analysed yet" body="The analysis stage has not run for this interaction." />}
          {analysis.data && (
            <div className="stack">
              {analysis.data.summary && <p className="small"><strong>Summary:</strong> {analysis.data.summary}</p>}
              <p className="small"><strong>Intent:</strong> {analysis.data.intent ?? "Not detected"}</p>
              <p className="small"><strong>Products:</strong> {analysis.data.products?.join(", ") || "None detected"}</p>
              <p className="small"><strong>Objections:</strong> {analysis.data.objections?.length ?? 0} detected</p>
              <p className="small"><strong>Competitors named:</strong> {analysis.data.competitors?.join(", ") || "None"}</p>
              <p className="small"><strong>Closing attempt:</strong> {analysis.data.closing_attempt ? "Yes" : "No"}</p>
              <p className="muted small">Verified conversion needs POS or CRM outcome data. It is not connected, so this outcome is the model’s reading only.</p>
            </div>
          )}
        </Card>
      </div>
    </>
  );
}
