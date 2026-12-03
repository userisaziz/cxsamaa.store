import { ArrowLeft, Pause, Play, Search } from "lucide-react";
import { useMemo, useRef, useState } from "react";
import { Card, CardHead, DemoNotice, EmptyState, PageHead, StatusBadge } from "../components/ui";
import type { Tone } from "../components/ui";
import { DEMO_INTERACTIONS, DEMO_TRANSCRIPT } from "../data/demo";

const TONE: Record<string, Tone> = { Completed: "ok", Analysing: "warn", Failed: "bad" };

export function InteractionsList({ onOpen }: { onOpen: (id: string) => void }) {
  const [query, setQuery] = useState("");
  const [processing, setProcessing] = useState("all");
  const rows = useMemo(() => DEMO_INTERACTIONS.filter((i) =>
    (processing === "all" || i.processing === processing) &&
    `${i.id} ${i.store} ${i.salesperson}`.toLowerCase().includes(query.toLowerCase())), [query, processing]);
  return (
    <>
      <PageHead title="Interactions" sub="Customer conversations, after segmentation and speaker detection." />
      <DemoNotice what="The interaction list" />
      <Card style={{ marginTop: 16 }}>
        <CardHead title="All interactions" sub={`${rows.length} shown`}
          actions={
            <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
              <label className="search" style={{ minWidth: 200 }}><Search size={16} aria-hidden="true" />
                <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search ID, store, salesperson" aria-label="Search interactions" /></label>
              <select className="select" value={processing} onChange={(e) => setProcessing(e.target.value)} aria-label="Processing status">
                <option value="all">All statuses</option><option>Completed</option><option>Analysing</option><option>Failed</option>
              </select>
            </div>}
        />
        {rows.length === 0 ? <EmptyState title="No interactions match" body="Change the search or status." /> : (
          <div className="table-wrap"><table className="data">
            <thead><tr><th>Interaction</th><th>Store</th><th>Salesperson</th><th>When</th><th className="num">Duration</th><th>Processing</th><th>Outcome</th></tr></thead>
            <tbody>{rows.map((i) => (
              <tr key={i.id}>
                <td><button className="row-link" onClick={() => onOpen(i.id)}>{i.id}</button></td>
                <td>{i.store}</td><td>{i.salesperson}</td><td className="muted">{i.at}</td>
                <td className="num">{i.duration}</td>
                <td><StatusBadge tone={TONE[i.processing] ?? "neutral"}>{i.processing}</StatusBadge></td>
                <td className="muted">{i.outcome}</td>
              </tr>))}</tbody>
          </table></div>)}
      </Card>
    </>
  );
}

function fmt(t: number): string {
  const m = Math.floor(t / 60), s = Math.floor(t % 60);
  return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
}

export function InteractionDetail({ id, onBack }: { id: string; onBack: () => void }) {
  const meta = DEMO_INTERACTIONS.find((i) => i.id === id) ?? DEMO_INTERACTIONS[0];
  const [playing, setPlaying] = useState(false);
  const [time, setTime] = useState(0);
  const total = 33;
  const audioRef = useRef<HTMLInputElement>(null);
  const active = DEMO_TRANSCRIPT.findIndex((r) => time >= r.t && time < r.end);

  return (
    <>
      <button className="btn sm" onClick={onBack} style={{ marginBottom: 12 }}><ArrowLeft size={14} aria-hidden="true" /> All interactions</button>
      <PageHead title={meta.id} sub={`${meta.store} · ${meta.salesperson} · ${meta.at} · ${meta.duration}`}
        actions={<><StatusBadge tone={TONE[meta.processing] ?? "neutral"}>{meta.processing}</StatusBadge><StatusBadge tone="neutral">Outcome: {meta.outcome}</StatusBadge></>} />
      <DemoNotice what="This recording and transcript" />
      <div className="grid split-2" style={{ marginTop: 16 }}>
        <div className="grid" style={{ gap: 16 }}>
          <Card>
            <CardHead title="Audio" sub="Seek to any line in the transcript" />
            <div className="audio">
              <button className="play" aria-label={playing ? "Pause" : "Play"} onClick={() => setPlaying((p) => !p)}>
                {playing ? <Pause size={16} /> : <Play size={16} />}
              </button>
              <input ref={audioRef} className="range" type="range" min={0} max={total} step={0.1} value={time}
                aria-label="Seek audio" aria-valuetext={fmt(time)} onChange={(e) => setTime(Number(e.target.value))} />
              <span className="tabular small muted">{fmt(time)} / {fmt(total)}</span>
            </div>
          </Card>
          <Card>
            <CardHead title="Transcript" sub="Speaker labels, timestamps and detected events. Tap a line to seek." />
            <div role="list" aria-label="Transcript">
              {DEMO_TRANSCRIPT.map((r, i) => (
                <div role="listitem" key={i}>
                  <button className="transcript-row" aria-current={i === active ? "true" : undefined} onClick={() => setTime(r.t)}>
                    <span className="ts">{fmt(r.t)}</span>
                    <span className="speaker">{r.speaker}{r.confidence < 0.7 && <span className="tag">{Math.round(r.confidence * 100)}% sure</span>}</span>
                    <span>
                      {r.text}
                      {r.tags.map((t) => <span className="tag" key={t}>{t}</span>)}
                    </span>
                  </button>
                </div>
              ))}
            </div>
          </Card>
        </div>
        <Card>
          <CardHead title="Context" sub="Summary and detected signals" />
          <p className="small" style={{ marginBottom: 12 }}>
            <strong>Summary (model):</strong> The customer wanted a lightweight monsoon jacket and raised a price concern. The salesperson offered a cheaper alternative. Treat the summary as interpretation until reviewed.
          </p>
          <ul className="small" style={{ paddingLeft: 18, lineHeight: 1.8 }}>
            <li>Greeting within 15 seconds: yes</li>
            <li>Product mentioned: monsoon jacket</li>
            <li>Objection: price (at 00:19)</li>
            <li>Speaker identity: salesperson matched with high confidence; customer unmatched</li>
          </ul>
          <p className="muted small" style={{ marginTop: 12 }}>Corrections are audited. Original transcript is kept. Corrections need an authorised reviewer.</p>
        </Card>
      </div>
    </>
  );
}
