import { useEffect, useMemo, useState } from "react";
import { api, errorText, type Schemas } from "../api/client";
import { useTable } from "../lib/table";
import { NoMatches, SortTh, TableSearch } from "../components/TableTools";

type Raw = Schemas["RawObjectOut"];
type RunStatus = Schemas["RunStatusOut"];

const STAGES = [
  "preprocess",
  "stt",
  "diarization",
  "turns",
  "roles",
  "segmentation",
  "extract-audio",
  "analyze",
  "scoring",
];

function bytes(n: number) {
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  return `${(n / (1024 * 1024)).toFixed(1)} MB`;
}

export default function Runs() {
  const [objects, setObjects] = useState<Raw[]>([]);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [recordingId, setRecordingId] = useState("");
  const [status, setStatus] = useState<RunStatus | null>(null);
  const [stage, setStage] = useState("");
  const [message, setMessage] = useState("");
  type RawCol = "key" | "size" | "recording" | "new";
  const accessors = useMemo(
    () => ({
      key: (o: Raw) => o.key,
      size: (o: Raw) => o.size,
      recording: (o: Raw) => o.recording_id ?? "",
      new: (o: Raw) => (o.is_new ? 1 : 0),
    }),
    [],
  );
  const table = useTable<Raw, RawCol>(objects, accessors, { key: "key", dir: "asc" });

  async function refresh() {
    try {
      setObjects(await api<Raw[]>("GET", "/admin/runs/raw-objects"));
      setMessage("");
    } catch (e) {
      setMessage(errorText(e));
    }
  }
  useEffect(() => {
    refresh();
  }, []);

  async function startSelected() {
    const ids = objects
      .filter((o) => selected.has(o.key) && o.recording_id)
      .map((o) => o.recording_id as string);
    if (ids.length === 0) return setMessage("Select uploads that already have a recording.");
    try {
      const out = await api<Schemas["StartRunsOut"]>("POST", "/admin/runs", {
        recording_ids: ids,
      });
      setMessage(`Started ${out.started.length}, skipped ${out.skipped.length}.`);
    } catch (e) {
      setMessage(errorText(e));
    }
  }

  async function control(action: "pause" | "resume" | "cancel") {
    if (!recordingId) return setMessage("Enter a recording id.");
    try {
      setStatus(await api<RunStatus>("POST", `/admin/runs/${recordingId}/${action}`));
      setMessage(`${action}: done`);
    } catch (e) {
      setMessage(errorText(e));
    }
  }

  async function rerun() {
    if (!recordingId || !stage) return setMessage("Enter a recording id and a stage.");
    try {
      setStatus(await api<RunStatus>("POST", `/admin/runs/${recordingId}/rerun-from/${stage}`));
      setMessage(`Rerun from ${stage} queued.`);
    } catch (e) {
      setMessage(errorText(e));
    }
  }

  return (
    <div className="stack-lg">
      <section className="stack">
        <div className="row-between">
          <h3 style={{ fontSize: 14 }}>Raw uploads</h3>
          <button className="btn sm" onClick={refresh}>Refresh</button>
        </div>
        {objects.length === 0 ? (
          <p className="muted small">No uploads in storage yet.</p>
        ) : (
          <>
          <TableSearch value={table.query} onChange={table.setQuery} label="Search uploads" shown={table.shown} total={table.total} />
          {table.view.length === 0 && <NoMatches onClear={() => table.setQuery("")} />}
          <div className="table-wrap">
            <table className="data">
              <thead>
                <tr>
                  <th scope="col"><span className="sr-only">Select</span></th>
                  <SortTh col="key" label="File" sort={table.sort} onSort={table.toggle} />
                  <SortTh col="size" label="Size" sort={table.sort} onSort={table.toggle} num />
                  <SortTh col="recording" label="Recording" sort={table.sort} onSort={table.toggle} />
                  <SortTh col="new" label="New" sort={table.sort} onSort={table.toggle} />
                </tr>
              </thead>
              <tbody>
                {table.view.map((o) => (
                  <tr key={o.key}>
                    <td>
                      <input
                        type="checkbox"
                        aria-label={`Select ${o.key}`}
                        checked={selected.has(o.key)}
                        onChange={(e) => {
                          const next = new Set(selected);
                          e.target.checked ? next.add(o.key) : next.delete(o.key);
                          setSelected(next);
                        }}
                      />
                    </td>
                    <td>{o.key}</td>
                    <td className="num">{bytes(o.size)}</td>
                    <td className="muted">{o.recording_id ? o.recording_id.slice(0, 8) : "Not recorded"}</td>
                    <td>{o.is_new ? <span className="badge ok">new</span> : <span className="muted">no</span>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          </>
        )}
        <div>
          <button className="btn primary" onClick={startSelected} disabled={objects.length === 0}>
            Start selected
          </button>
        </div>
      </section>

      <section className="stack">
        <h3 style={{ fontSize: 14 }}>Run control</h3>
        <div className="stack">
          <label className="stack" style={{ gap: 6 }}>
            <span className="small muted">Recording id</span>
            <input
              className="input"
              value={recordingId}
              onChange={(e) => setRecordingId(e.target.value)}
              placeholder="Paste a recording id"
            />
          </label>
          <div className="row" style={{ gap: 8, flexWrap: "wrap" }}>
            <button className="btn" onClick={() => control("pause")}>Pause</button>
            <button className="btn" onClick={() => control("resume")}>Resume</button>
            <button className="btn danger" onClick={() => control("cancel")}>Cancel</button>
          </div>
          <div className="row" style={{ gap: 8, flexWrap: "wrap", alignItems: "flex-end" }}>
            <label className="stack" style={{ gap: 6 }}>
              <span className="small muted">Rerun from stage</span>
              <select className="select" value={stage} onChange={(e) => setStage(e.target.value)}>
                <option value="">Choose a stage</option>
                {STAGES.map((s) => (
                  <option key={s} value={s}>{s}</option>
                ))}
              </select>
            </label>
            <button className="btn" onClick={rerun}>Rerun</button>
          </div>
        </div>
        {status && (
          <details>
            <summary className="small muted">Last response</summary>
            <pre className="code small" style={{ whiteSpace: "pre-wrap" }}>{JSON.stringify(status, null, 2)}</pre>
          </details>
        )}
        {message && <p role="status" className="notice">{message}</p>}
      </section>
    </div>
  );
}
