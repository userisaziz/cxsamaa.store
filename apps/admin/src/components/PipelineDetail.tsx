import { useMemo } from "react";
import { EmptyState, ErrorState, Skeleton } from "./ui";
import { useApi } from "../lib/useApi";

interface Span { start: number; end: number }
interface Word { word: string; start: number; end: number; confidence: number | null }
interface Turn extends Span { id: string; speaker: string; role: string | null; text: string; words: Word[] }
interface Speaker {
  label: string; role: string | null; role_confidence: number | null; talk_seconds: number; talk_share: number;
  turns: number; words: number; avg_confidence: number | null;
}
interface Detail {
  recording_id: string; status: string; duration_seconds: number; settings_version: number | null;
  preprocess: { needs_chunking: boolean; chunks: { index: number; start: number; end: number }[]; vad_segments: Span[]; speech_seconds: number; speech_ratio: number | null };
  speakers: Speaker[]; turns: Turn[]; word_count: number; words_truncated: boolean;
}
interface Wave { duration_seconds: number; bins: number; peaks: number[] }

const SPEAKER_SLOTS = 4;
const BINS = 240;

/** m:ss.s, always with the tenth of a second so short turns stay distinguishable. */
export function clock(seconds: number): string {
  const s = Math.max(0, seconds);
  const m = Math.floor(s / 60);
  return `${m}:${(s - m * 60).toFixed(1).padStart(4, "0")}`;
}

/** A tick step that gives about six labels across the timeline. */
function tickStep(duration: number): number {
  const raw = duration / 6;
  const steps = [0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300];
  return steps.find((s) => s >= raw) ?? 600;
}

function confidenceClass(c: number | null): string {
  if (c === null) return "";
  if (c >= 0.9) return "";
  if (c >= 0.7) return "conf-mid";
  return "conf-low";
}

function Ruler({ duration }: { duration: number }) {
  const step = tickStep(duration);
  const ticks: number[] = [];
  for (let t = 0; t <= duration + 1e-6; t += step) ticks.push(t);
  return (
    <div className="pd-ruler" aria-hidden="true">
      {ticks.map((t, i) => (
        <span
          key={t}
          className={i === 0 ? "pd-tick-first" : i === ticks.length - 1 ? "pd-tick-last" : undefined}
          style={{ left: `${(t / duration) * 100}%` }}
        >
          {clock(t)}
        </span>
      ))}
    </div>
  );
}

/**
 * Everything the pipeline did to one recording, in four stages, drawn from stored data:
 * 1. preprocessing and VAD (speech regions and chunks), 2. speaker diarization and roles,
 * 3. transcription with word confidence, 4. reconciliation by speaker.
 */
export function PipelineDetail({ recordingId, pollMs }: { recordingId: string; pollMs?: number }) {
  const detail = useApi<Detail>(`/recordings/${recordingId}/pipeline-detail`, pollMs);
  const wave = useApi<Wave>(`/recordings/${recordingId}/waveform?bins=${BINS}`, pollMs);

  const model = useMemo(() => {
    const d = detail.data;
    if (!d) return null;
    const order = d.speakers.map((s) => s.label);
    const colour = (label: string) => `var(--spk-${(order.indexOf(label) % SPEAKER_SLOTS) + 1})`;
    const duration = Math.max(d.duration_seconds, wave.data?.duration_seconds ?? 0, 0.001);
    const pct = (t: number) => `${(Math.min(Math.max(t, 0), duration) / duration) * 100}%`;
    const width = (s: number, e: number) => `${((e - s) / duration) * 100}%`;
    const inside = <T extends Span>(t: number, spans: T[]): T | undefined => spans.find((x) => t >= x.start && t < x.end);
    const peaks = wave.data?.peaks ?? [];
    const bars = peaks.map((peak, i) => {
      const t = ((i + 0.5) / peaks.length) * duration;
      const owner = inside<Turn>(t, d.turns);
      const speech = inside<Span>(t, d.preprocess.vad_segments);
      return { peak, colour: owner ? colour(owner.speaker) : speech ? "var(--ink-2)" : "var(--track)", speech: Boolean(speech) };
    });
    const allWords = d.turns.flatMap((t) => t.words);
    const confs = allWords.map((w) => w.confidence).filter((c): c is number => c !== null);
    const avgConf = confs.length ? confs.reduce((a, b) => a + b, 0) / confs.length : null;
    return { d, order, colour, duration, pct, width, bars, avgConf };
  }, [detail.data, wave.data]);

  if (detail.loading && !detail.data) return <Skeleton />;
  if (detail.error) return <ErrorState message={detail.error} onRetry={detail.retry} />;
  if (!model || model.d.turns.length === 0) {
    return (
      <EmptyState
        title="No pipeline detail yet"
        body="Speech regions, speakers, words and reconciliation appear here once the recording has been transcribed."
      />
    );
  }
  const { d, duration, pct, width, colour, bars } = model;

  return (
    <div className="pd">
      <div className="pd-kpis">
        <div className="pd-kpi"><div className="kpi-label">Duration</div><div className="kpi-value">{clock(duration)}</div></div>
        <div className="pd-kpi"><div className="kpi-label">Speech (VAD)</div><div className="kpi-value">{d.preprocess.speech_ratio === null ? "Not recorded" : `${Math.round(d.preprocess.speech_ratio * 100)}%`}</div></div>
        <div className="pd-kpi"><div className="kpi-label">Speakers</div><div className="kpi-value">{d.speakers.length}</div></div>
        <div className="pd-kpi"><div className="kpi-label">Turns</div><div className="kpi-value">{d.turns.length}</div></div>
        <div className="pd-kpi"><div className="kpi-label">Words</div><div className="kpi-value">{d.word_count}{d.words_truncated ? "+" : ""}</div></div>
        <div className="pd-kpi"><div className="kpi-label">Word confidence</div><div className="kpi-value">{model.avgConf === null ? "Not recorded" : `${Math.round(model.avgConf * 100)}%`}</div></div>
      </div>

      <section className="pd-step" aria-label="Stage 1, preprocessing and voice activity">
        <h4>Stage 1: preprocessing and voice activity</h4>
        <p className="muted small">
          {d.preprocess.needs_chunking ? "Split into parts for processing." : "Processed as one part."}
          {d.settings_version !== null ? ` Settings version ${d.settings_version}.` : ""}
        </p>
        <div className="pd-plot">
          <div className="pd-wave" role="img" aria-label="Waveform with speech regions">
            {bars.map((b, i) => (<span key={i} style={{ height: `${Math.max(6, b.peak * 100)}%`, background: b.speech ? "var(--accent)" : "var(--track)" }} />))}
          </div>
          {d.preprocess.chunks.slice(1).map((c) => (
            <div key={c.index} className="pd-chunk-line" style={{ left: pct(c.start) }} title={`Part ${c.index + 1} starts at ${clock(c.start)}`} />
          ))}
        </div>
        <div className="pd-vad" aria-label="Voice activity">
          {d.preprocess.vad_segments.map((v, i) => (
            <div key={i} className="pd-vad-seg" style={{ left: pct(v.start), width: width(v.start, v.end) }} title={`Speech ${clock(v.start)} to ${clock(v.end)}`} />
          ))}
        </div>
        <Ruler duration={duration} />
        <p className="muted small">{d.preprocess.vad_segments.length} speech regions, {d.preprocess.speech_seconds.toFixed(1)} s of speech.</p>
      </section>

      <section className="pd-step" aria-label="Stage 2, speaker diarization">
        <h4>Stage 2: speaker diarization and roles</h4>
        <div className="pd-wave" role="img" aria-label="Waveform coloured by speaker">
          {bars.map((b, i) => (<span key={i} style={{ height: `${Math.max(6, b.peak * 100)}%`, background: b.colour }} />))}
        </div>
        <div className="pd-track">
          {d.turns.map((t) => (
            <div key={t.id} className="pd-block" title={`${t.speaker} ${clock(t.start)} to ${clock(t.end)}`}
              style={{ left: pct(t.start), width: width(t.start, t.end), ["--spk" as string]: colour(t.speaker) }}>
              <span className="pd-time">{clock(t.start)}</span> <strong>{t.speaker}</strong>
              {t.role ? <span className="muted"> {t.role}</span> : null}
            </div>
          ))}
        </div>
        <Ruler duration={duration} />
        <div className="table-wrap" style={{ marginTop: 12 }}>
          <table className="data">
            <thead>
              <tr>
                <th scope="col">Speaker</th>
                <th scope="col">Role</th>
                <th scope="col">Talk share</th>
                <th scope="col" className="num">Talk time</th>
                <th scope="col" className="num">Turns</th>
                <th scope="col" className="num">Words</th>
                <th scope="col" className="num">Word confidence</th>
              </tr>
            </thead>
            <tbody>
              {d.speakers.map((s) => (
                <tr key={s.label}>
                  <td><span className="pd-chip" style={{ ["--spk" as string]: colour(s.label) }}>{s.label}</span></td>
                  <td>
                    {s.role ? <span className="badge">{s.role}</span> : <span className="muted">Not classified</span>}
                    {s.role_confidence !== null ? <span className="muted small"> {Math.round(s.role_confidence * 100)}%</span> : null}
                  </td>
                  <td>
                    <div className="pd-table-share" aria-label={`${Math.round(s.talk_share * 100)}% of talk time`}>
                      <span style={{ width: `${Math.round(s.talk_share * 100)}%`, ["--spk" as string]: colour(s.label) }} />
                    </div>
                  </td>
                  <td className="num">{s.talk_seconds.toFixed(1)} s</td>
                  <td className="num">{s.turns}</td>
                  <td className="num">{s.words}</td>
                  <td className="num">{s.avg_confidence === null ? "Not recorded" : `${Math.round(s.avg_confidence * 100)}%`}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="pd-step" aria-label="Stage 3, transcription">
        <h4>Stage 3: transcription</h4>
        <div className="pd-legend" aria-label="Word confidence key">
          <span>Underline shows word confidence:</span>
          <span>under 70% solid</span>
          <span>70 to 89% dotted</span>
          <span>90% and above plain</span>
        </div>
        <ol className="pd-text" style={{ listStyle: "none", padding: 0, margin: "12px 0 0" }}>
          {d.turns.map((t) => (
            <li key={t.id} className="pd-row" style={{ ["--spk" as string]: colour(t.speaker) }}>
              <span className="pd-time">{clock(t.start)}</span>
              <span className="pd-bar" aria-hidden="true" />
              <span>
                <span className="pd-who">{t.speaker}{t.role ? `, ${t.role}` : ""}</span>
                <span className="pd-words">
                  {t.words.length > 0
                    ? t.words.map((w, i) => (
                        <span key={i} className={`pd-word ${confidenceClass(w.confidence)}`} title={`${w.word}, ${w.confidence === null ? "confidence not reported" : `${Math.round(w.confidence * 100)}% confidence`}, ${clock(w.start)}`}>
                          {w.word}{i < t.words.length - 1 ? " " : ""}
                        </span>
                      ))
                    : t.text}
                </span>
              </span>
            </li>
          ))}
        </ol>
      </section>

      <section className="pd-step" aria-label="Stage 4, reconciliation">
        <h4>Stage 4: reconciliation by speaker</h4>
        <div className="pd-lines">
          {model.order.map((label) => {
            const role = d.speakers.find((s) => s.label === label)?.role;
            return (
              <div key={label} className="pd-line">
                <span className="pd-chip" style={{ ["--spk" as string]: colour(label) }}>
                  {label}{role ? ` · ${role}` : ""}
                </span>
                <div className="pd-lane">
                  {d.turns.filter((t) => t.speaker === label).map((t) => (
                    <div key={t.id} className="pd-card" title={t.text} style={{ left: pct(t.start), width: width(t.start, t.end), ["--spk" as string]: colour(label) }}>
                      <p>{t.text}</p>
                      <span className="pd-time">{clock(t.start)} to {clock(t.end)}</span>
                    </div>
                  ))}
                </div>
              </div>
            );
          })}
        </div>
      </section>
    </div>
  );
}
